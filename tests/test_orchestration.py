"""Orchestration : flows Kestra, suivi des étapes, recalcul de l'historique, alertes, surveillance."""
import subprocess
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import openpyxl
import psycopg
import pytest
from ruamel.yaml import YAML

from sport.alerter import rediger_alerte
from sport.base import connexion
from sport.charger_fichiers import FICHIER_RH, FICHIER_SPORT, charger_dossier
from sport.etape import etat_temps_reel
from sport.notifier import envoyer_slack
from sport.nouvelle_activite import ajouter
from sport.recalculer import changer_taux, indicateurs, recalculer
from sport.suivi import resume, suivre
from tests.test_charger_fichiers import ligne_rh, ligne_sport
from tests.test_temps_reel import faux_slack  # noqa: F401 (fixture)

FLOWS = Path(__file__).parent.parent / "kestra" / "flows"
JOUR = date.today()


def ecrire(dossier, *rh):
    """Écrit les deux fichiers Excel reçus, avec les salariés donnés."""
    for nom, lignes in ((FICHIER_RH, rh), (FICHIER_SPORT, [ligne_sport(l["ID salarié"]) for _, l in rh])):
        classeur = openpyxl.Workbook()
        classeur.active.append(list(lignes[0][1]))
        for _, ligne in lignes:
            classeur.active.append(list(ligne.values()))
        classeur.save(dossier / nom)


@pytest.fixture
def fichiers(tmp_path, monkeypatch):
    monkeypatch.setenv("DOSSIER_DONNEES", str(tmp_path))
    return tmp_path


# --- Flows ---

def test_flow_dans_l_ordre_sans_simulateur():
    texte = (FLOWS / "pipeline.yml").read_text(encoding="utf-8")
    flow = YAML(typ="safe").load(texte)
    commandes = [c for t in flow["tasks"] for c in t["commands"]]
    assert commandes == [f"python -m sport.etape {e}" for e in ("charger", "trajets", "calculer", "controler")]
    assert "sport.simuler" not in texte  # il remplacerait l'historique : jamais dans un flow planifié
    assert flow["errors"] and flow["triggers"][0]["cron"]
    # Une donnée fausse le reste : seul le contrôle n'est pas relancé.
    assert [t["id"] for t in flow["tasks"] if "retry" not in t] == ["controler"]


def test_execution_planifiee_garde_les_activites_en_direct(conn, fichiers):
    ecrire(fichiers, ligne_rh(1), ligne_rh(2))
    conn.execute("SET LOCAL ROLE pipeline")
    charger_dossier(conn)
    id_activite = ajouter(conn, 2, "Yoga", None, 60, "saisie en direct")
    for _ in range(2):  # deux matins de suite
        assert charger_dossier(conn)[2] == 0
        recalculer(conn, JOUR)
    assert conn.execute("SELECT id_activite FROM sport.activites").fetchall() == [(id_activite,)]
    assert conn.execute("SELECT nb_activites FROM rh.eligibilite WHERE id_salarie = 2").fetchone() == (1,)


def test_fichier_tronque_n_efface_pas_une_activite_en_direct(conn, fichiers):
    ecrire(fichiers, ligne_rh(1), ligne_rh(2))
    charger_dossier(conn)
    ajouter(conn, 2, "Yoga", None, 60, None)
    ecrire(fichiers, ligne_rh(1))
    _, anomalies, retires = charger_dossier(conn)
    assert retires is None and "--retirer-partis" in anomalies[-1]["message"]
    assert conn.execute("SELECT count(*) FROM sport.activites").fetchone() == (1,)
    assert charger_dossier(conn, retirer_partis=True)[2] == 1  # départ confirmé par une personne


# --- Recalcul de l'historique ---

def test_changer_le_taux_recalcule_toutes_les_dates(conn, fichiers):
    ecrire(fichiers, ligne_rh(1), ligne_rh(2, Moyen_de_déplacement="Marche/running"))
    charger_dossier(conn)
    conn.execute("UPDATE rh.salaries SET distance_domicile_km = 5 WHERE id_salarie = 1")  # le 2 reste à vérifier
    hier = JOUR - timedelta(days=1)
    recalculer(conn, hier)
    recalculer(conn, JOUR)
    assert indicateurs(conn) == {j: (Decimal("0.05"), 2000, 2000, 0) for j in (hier, JOUR)}
    changer_taux(conn, 7.0)
    recalculer(conn, JOUR)
    assert indicateurs(conn) == {j: (Decimal("0.07"), 2800, 2800, 0) for j in (hier, JOUR)}


def test_changer_un_fichier_met_a_jour_les_resultats(conn, fichiers):
    ecrire(fichiers, ligne_rh(1))
    charger_dossier(conn)
    recalculer(conn, JOUR)
    ecrire(fichiers, ligne_rh(1, Salaire_brut=50000.0))
    charger_dossier(conn)
    recalculer(conn, JOUR)
    assert indicateurs(conn)[JOUR][2] == 2500  # en attente : 5 % de 50 000


def test_taux_absurde_refuse(conn):
    with pytest.raises(ValueError):
        changer_taux(conn, 700)


# --- Suivi ---

@pytest.fixture
def lignes_suivi():
    """suivre() valide ses lignes dans sa propre connexion : on les efface après le test."""
    with connexion("admin") as admin:
        admin.autocommit = True
        yield lambda: admin.execute(
            "SELECT etat, lignes, message, fin IS NOT NULL FROM suivi.etapes WHERE flux = 'test' ORDER BY id").fetchall()
        admin.execute("DELETE FROM suivi.etapes WHERE flux = 'test'")


def test_suivi_reussite_puis_echec(lignes_suivi):
    with suivre("charger", "test") as mesure:
        mesure.lignes = 161
    with pytest.raises(RuntimeError):
        with suivre("charger", "test"):
            raise RuntimeError("panne\nDETAIL: ligne avec un salaire")
    assert lignes_suivi() == [("reussie", 161, None, True), ("echouee", None, "RuntimeError : panne", True)]


def test_resume_sans_detail():
    assert resume(ValueError("première\nseconde")) == "ValueError : première"
    assert resume(ValueError()) == "ValueError : "


@pytest.mark.parametrize("vue", ["suivi_etapes", "suivi_temps_reel", "historique_indicateurs"])
def test_power_bi_lit_le_suivi_sans_donnee_personnelle(conn, vue):
    conn.execute("SET LOCAL ROLE powerbi")
    colonnes = {c.name for c in conn.execute(f"SELECT * FROM bi.{vue}").description}
    assert not colonnes & {"id_salarie", "nom", "prenom", "salaire_brut_annuel", "adresse", "message", "contenu"}
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SELECT message FROM suivi.etapes")


# --- Surveillance et alerte ---

@pytest.fixture
def temps_reel(conn, fichiers):
    conn.execute("DELETE FROM suivi.rejets")
    conn.execute("DELETE FROM suivi.etapes")
    conn.execute("DELETE FROM sport.evenements")
    ecrire(fichiers, ligne_rh(1))
    charger_dossier(conn)
    ajouter(conn, 1, "Yoga", None, 60, None, datetime.now())
    return conn


def test_evenement_recent_sans_alerte(temps_reel):
    assert etat_temps_reel(temps_reel) == (1, None)


def test_evenement_bloque_alerte(temps_reel):
    temps_reel.execute("UPDATE sport.evenements SET cree_le = now() - interval '6 minutes'")
    assert "360 s d'attente" in etat_temps_reel(temps_reel)[1]


def test_un_rejet_n_alerte_qu_une_fois(temps_reel):
    temps_reel.execute("INSERT INTO suivi.rejets (recu_le, raison) VALUES (now() - interval '1 minute', 'test')")
    assert "1 nouveau(x) rejet(s)" in etat_temps_reel(temps_reel)[1]
    temps_reel.execute("INSERT INTO suivi.etapes (flux, etape, etat) VALUES ('test', 'surveiller', 'echouee')")
    assert etat_temps_reel(temps_reel)[1] is None


def test_alerte_vers_un_faux_slack(faux_slack):  # noqa: F811
    httpd, url = faux_slack()
    envoyer_slack(rediger_alerte("pipeline", "charger", "abc", "http://127.0.0.1/abc"), url)
    assert "« pipeline », étape « charger »" in httpd.recus[0] and "http://127.0.0.1/abc" in httpd.recus[0]


def test_alerte_a_blanc_sans_webhook(monkeypatch):
    # Une espace et non du vide : Windows efface une variable vide, et le vrai webhook du .env serait relu.
    for cle, valeur in {"FLUX": "pipeline", "TACHE": "charger", "SLACK_WEBHOOK_URL": " ", "PYTHONUTF8": "1"}.items():
        monkeypatch.setenv(cle, valeur)
    sortie = subprocess.run([sys.executable, "-m", "sport.alerter"], capture_output=True, encoding="utf-8", check=True)
    assert "[à blanc]" in sortie.stdout and "étape « charger »" in sortie.stdout
