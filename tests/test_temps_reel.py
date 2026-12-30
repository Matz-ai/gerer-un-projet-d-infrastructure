"""Flux temps réel sur la vraie base : quels événements naissent, qui peut y toucher, relais et notifieur."""
import json
import threading
from datetime import date, datetime, timedelta

import psycopg
import pytest

from sport.calculer import calculer
from sport.charger_salaries import charger, lire
from sport.notifier import traiter
from sport.nouvelle_activite import ajouter
from sport.relais import relayer
from sport.simuler import enregistrer, simuler
from tests.faux_slack import serveur

SALARIE = 90001  # Alice, fichier fictif


class FauxProducteur:
    """Remplace Redpanda : garde les messages, et peut refuser d'en accuser réception."""

    def __init__(self, en_panne=False):
        self.messages, self.en_panne = [], en_panne

    def produce(self, topic, value, key=None, headers=None, on_delivery=None):
        self.messages.append((topic, value, headers))
        if on_delivery:
            on_delivery("Redpanda injoignable" if self.en_panne else None, None)

    def flush(self, timeout=None):
        return 0


@pytest.fixture
def base(conn):
    charger(conn, lire())
    return conn


@pytest.fixture
def faux_slack():
    lances = []

    def demarrer(panne_s=0):
        httpd = serveur(panne_s=panne_s)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        lances.append(httpd)
        return httpd, f"http://127.0.0.1:{httpd.server_port}/webhook"

    yield demarrer
    for httpd in lances:
        httpd.shutdown()


def nouvelle_activite(conn, fin=None, commentaire=None):
    conn.execute("SET LOCAL ROLE pipeline")  # le déclencheur doit marcher avec le rôle limité
    id_activite = ajouter(conn, SALARIE, "Vélo", 32.4, 75, commentaire, fin)
    conn.execute("RESET ROLE")
    return id_activite


def evenement(conn, id_activite):
    return conn.execute("SELECT contenu, publie_le, envoye_le FROM sport.evenements WHERE id_activite = %s",
                        (id_activite,)).fetchone()


def message_publie(conn, id_activite):
    """Le message tel que le relais l'aurait publié dans Redpanda."""
    return json.dumps(evenement(conn, id_activite)[0]).encode()


def test_historique_simule_silencieux(base):
    avant = base.execute("SELECT count(*) FROM sport.evenements").fetchone()[0]
    salaries = base.execute("SELECT id_salarie, sport_declare FROM rh.salaries ORDER BY 1").fetchall()
    enregistrer(base, simuler(salaries, date.today()))
    assert base.execute("SELECT count(*) FROM sport.activites").fetchone()[0] > 2000
    assert base.execute("SELECT count(*) FROM sport.evenements").fetchone()[0] == avant


def test_activite_reelle_sans_donnee_rh_sensible(base):
    contenu = evenement(base, nouvelle_activite(base, commentaire="Col franchi"))[0]
    assert set(contenu) == {"id_activite", "prenom", "nom", "type_sport", "distance_m",
                            "date_debut", "date_fin", "commentaire", "cree_le"}
    assert (contenu["prenom"], contenu["distance_m"], contenu["commentaire"]) == ("Alice", 32400, "Col franchi")


def test_activite_ancienne_silencieuse(base):
    # Un import tardif d'activités passées ne doit pas inonder Slack.
    assert evenement(base, nouvelle_activite(base, fin=datetime.now() - timedelta(days=3))) is None


@pytest.mark.parametrize("requete", [
    "SELECT * FROM rh.salaries",
    "SELECT * FROM sport.activites",
    "UPDATE sport.evenements SET contenu = '{}'",
    "DELETE FROM sport.evenements",
    "INSERT INTO sport.evenements (id_activite, contenu) VALUES (-1, '{}')",
])
def test_temps_reel_au_moindre_privilege(conn, requete):
    conn.execute("SET LOCAL ROLE temps_reel")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(requete)


def test_relais_coche_apres_accuse_de_reception(base):
    id_activite = nouvelle_activite(base)
    base.execute("SET LOCAL ROLE temps_reel")
    with pytest.raises(RuntimeError):
        relayer(base, FauxProducteur(en_panne=True))
    assert evenement(base, id_activite)[1] is None  # Redpanda n'a pas confirmé : l'événement reste en attente
    producteur = FauxProducteur()
    assert relayer(base, producteur) >= 1
    assert evenement(base, id_activite)[1] is not None
    assert relayer(base, producteur) == 0  # pas de seconde publication


def test_notifieur_a_blanc_puis_doublon(base, caplog):
    id_activite = nouvelle_activite(base)
    brut = message_publie(base, id_activite)
    base.execute("SET LOCAL ROLE temps_reel")
    caplog.set_level("INFO")
    assert traiter(brut, base, FauxProducteur(), url="") == "envoyé"
    assert "[à blanc]" in caplog.text and "Alice FICTIF-01" in caplog.text and "32,4 km" in caplog.text
    assert evenement(base, id_activite)[2] is not None
    assert traiter(brut, base, FauxProducteur(), url="") == "doublon"


@pytest.mark.parametrize("brut", [b"pas du json", json.dumps({"id_activite": -1, "prenom": "X", "nom": "Y",
    "type_sport": "Yoga", "date_debut": "2026-12-23T10:00", "date_fin": "2026-12-23T11:00"}).encode()])
def test_message_invalide_ou_inconnu_mis_de_cote(base, brut):
    base.execute("SET LOCAL ROLE temps_reel")
    producteur = FauxProducteur()
    assert traiter(brut, base, producteur, url="") == "rejeté"
    assert producteur.messages[0][:2] == ("activites.rejets", brut)
    base.execute("RESET ROLE")  # temps_reel écrit les rejets sans pouvoir les lire
    assert base.execute("SELECT count(*) FROM suivi.rejets WHERE recu_le = now()").fetchone() == (1,)


def test_slack_en_panne_puis_retabli(base, faux_slack):
    id_activite = nouvelle_activite(base)
    brut = message_publie(base, id_activite)
    base.execute("SET LOCAL ROLE temps_reel")
    _, url_en_panne = faux_slack(panne_s=60)
    with pytest.raises(Exception):
        traiter(brut, base, FauxProducteur(), url_en_panne)
    assert evenement(base, id_activite)[2] is None  # pas coché : le notifieur le réessaiera
    slack, url = faux_slack()
    assert traiter(brut, base, FauxProducteur(), url) == "envoyé"
    assert len(slack.recus) == 1 and "Alice FICTIF-01" in slack.recus[0] and "1 h 15" in slack.recus[0]


def test_demo_recalcule_les_jours(base):
    base.execute("SET LOCAL ROLE pipeline")
    for jour in range(14):
        ajouter(base, SALARIE, "Yoga", None, 60, None, fin=datetime.now() - timedelta(days=jour + 1))
    jours = "SELECT jours_bien_etre FROM rh.eligibilite WHERE id_salarie = %s AND date_reference = %s"
    calculer(base, date.today())
    assert base.execute(jours, (SALARIE, date.today())).fetchone()[0] == 0
    ajouter(base, SALARIE, "Yoga", None, 60, None)
    calculer(base, date.today())
    assert base.execute(jours, (SALARIE, date.today())).fetchone()[0] == 5
