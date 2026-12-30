"""Contrôles et chargement des vrais fichiers, sur des lignes fabriquées (aucune donnée réelle dans le dépôt)."""
from datetime import datetime
from decimal import Decimal

import pytest

from sport.charger_fichiers import FICHIER_RH, FICHIER_SPORT, charger, controler, dossier, lire_excel
from sport.charger_salaries import charger as charger_fictifs, lire as lire_fictifs
from sport.fichiers_fictifs import DOSSIER as DOSSIER_FICTIF


def ligne_rh(id_salarie=1, **modifs):
    ligne = {
        "ID salarié": float(id_salarie), "Nom": "Test", "Prénom": "Test", "BU": "R&D",
        "Date de naissance": datetime(1990, 1, 1), "Date d'embauche": datetime(2020, 1, 1),
        "Salaire brut": 40000.0, "Type de contrat": "CDI", "Nombre de jours de CP": 25.0,
        "Adresse du domicile": "1 Rue Test, 34000 Montpellier", "Moyen de déplacement": "Vélo/Trottinette/Autres",
    }
    ligne.update({cle.replace("_", " "): valeur for cle, valeur in modifs.items()})
    return id_salarie + 1, ligne


def ligne_sport(id_salarie=1, sport="Tennis"):
    return id_salarie + 1, {"ID salarié": float(id_salarie), "Pratique d'un sport": sport}


def gravites(anomalies):
    return [(a["id_salarie"], a["gravite"]) for a in anomalies]


def test_fichiers_corrects_sans_anomalie():
    salaries, anomalies = controler([ligne_rh(1), ligne_rh(2)], [ligne_sport(1), ligne_sport(2, None)])
    assert anomalies == []
    assert salaries[0] == {
        "id_salarie": 1, "nom": "Test", "prenom": "Test", "departement": "R&D", "salaire_brut_annuel": 40000.0,
        "moyen_deplacement": "velo", "adresse": "1 Rue Test, 34000 Montpellier", "sport_declare": "Tennis",
    }
    assert salaries[1]["sport_declare"] is None  # pas de sport déclaré : normal, pas une anomalie


def test_colonnes_inutiles_non_gardees():
    salaries, _ = controler([ligne_rh(1)], [ligne_sport(1)])
    assert not {"date_naissance", "date_embauche", "type_contrat", "jours_cp"} & set(salaries[0])


@pytest.mark.parametrize("lignes_rh, lignes_sport, attendu", [
    ([ligne_rh(1), ligne_rh(1)], [ligne_sport(1)], [(1, "bloquante")]),                 # double côté RH
    ([ligne_rh(1)], [ligne_sport(1), ligne_sport(1)], [(1, "bloquante")]),              # double côté sport
    ([ligne_rh(1), ligne_rh(2)], [ligne_sport(1)], [(2, "bloquante")]),                 # absent du fichier sportif
    ([ligne_rh(1)], [ligne_sport(1), ligne_sport(3)], [(3, "bloquante")]),              # absent du fichier RH
    ([ligne_rh(1, **{"ID salarié": None})], [], [(None, "bloquante")]),                 # identifiant vide
    ([ligne_rh(1, **{"ID salarié": 1.5})], [], [(None, "bloquante")]),                  # identifiant non entier
    ([ligne_rh(1, Salaire_brut=-1)], [ligne_sport(1)], [(1, "bloquante")]),
    ([ligne_rh(1, Salaire_brut="40 000")], [ligne_sport(1)], [(1, "bloquante")]),
    ([ligne_rh(1, Salaire_brut=3500)], [ligne_sport(1)], [(1, "avertissement")]),        # salaire mensuel ?
    ([ligne_rh(1, **{"Moyen de déplacement": "Roller"})], [ligne_sport(1)], [(1, "bloquante")]),
    ([ligne_rh(1, Nom=" ")], [ligne_sport(1)], [(1, "bloquante")]),
    ([ligne_rh(1, **{"Date d'embauche": "2020-13-01"})], [ligne_sport(1)], [(1, "avertissement")]),
    ([ligne_rh(1, **{"Date d'embauche": datetime(2099, 1, 1)})], [ligne_sport(1)], [(1, "avertissement")]),
    ([ligne_rh(1, **{"Date de naissance": datetime(2015, 1, 1)})], [ligne_sport(1)], [(1, "avertissement")]),
    ([ligne_rh(1, **{"Adresse du domicile": "Rue Inventée, Montpellier"})], [ligne_sport(1)], [(1, "avertissement")]),
    ([ligne_rh(1)], [ligne_sport(1, "Curling")], [(1, "avertissement")]),
])
def test_anomalies_signalees(lignes_rh, lignes_sport, attendu):
    assert gravites(controler(lignes_rh, lignes_sport)[1]) == attendu


def test_faute_de_frappe_corrigee_mais_signalee():
    salaries, anomalies = controler([ligne_rh(1)], [ligne_sport(1, "Runing")])
    assert salaries[0]["sport_declare"] == "Course à pied"
    assert gravites(anomalies) == [(1, "avertissement")] and "Runing" in anomalies[0]["message"]


def test_anomalie_bloquante_ne_change_pas_la_base(conn):
    salaries, anomalies = controler([ligne_rh(1)], [ligne_sport(1)])
    charger(conn, salaries, anomalies)
    salaries, anomalies = controler([ligne_rh(1, Salaire_brut=-1)], [ligne_sport(1)])
    assert charger(conn, salaries, anomalies) is None
    assert conn.execute("SELECT salaire_brut_annuel FROM rh.salaries").fetchall() == [(Decimal(40000),)]
    assert conn.execute("SELECT gravite FROM rh.anomalies_chargement").fetchall() == [("bloquante",)]


def test_relance_sans_doublon_et_jeu_fictif_retire(conn):
    charger_fictifs(conn, lire_fictifs())
    conn.execute("SET LOCAL ROLE pipeline")  # droits réels du pipeline, dont la suppression
    salaries, anomalies = controler([ligne_rh(1), ligne_rh(2)], [ligne_sport(1), ligne_sport(2)])
    assert charger(conn, salaries, anomalies) == len(lire_fictifs())
    assert charger(conn, salaries, anomalies) == 0
    assert conn.execute("SELECT id_salarie, source FROM rh.salaries ORDER BY 1").fetchall() == [
        (1, "officiel"), (2, "officiel")]


def test_salarie_parti_retire_avec_ses_activites(conn):
    salaries, anomalies = controler([ligne_rh(1), ligne_rh(2)], [ligne_sport(1), ligne_sport(2)])
    charger(conn, salaries, anomalies)
    conn.execute("""INSERT INTO sport.activites (id_salarie, date_debut, type_sport, date_fin)
                    VALUES (2, '2026-06-01 18:00', 'Yoga', '2026-06-01 19:00')""")
    salaries, anomalies = controler([ligne_rh(1)], [ligne_sport(1)])
    assert charger(conn, salaries, anomalies) == 1
    assert conn.execute("SELECT count(*) FROM sport.activites").fetchone()[0] == 0


# Contrôle des vrais fichiers, seulement s'ils sont présents sur ce poste (jamais dans le dépôt).
FICHIERS_FICTIFS = dossier().resolve() == DOSSIER_FICTIF.resolve()
VRAIS_FICHIERS = not FICHIERS_FICTIFS and all((dossier() / f).exists() for f in (FICHIER_RH, FICHIER_SPORT))


@pytest.mark.skipif(not VRAIS_FICHIERS, reason="vrais fichiers absents (DOSSIER_DONNEES)")
def test_vrais_fichiers():
    salaries, anomalies = controler(lire_excel(dossier() / FICHIER_RH), lire_excel(dossier() / FICHIER_SPORT))
    assert len(salaries) == 161
    assert not [a for a in anomalies if a["gravite"] == "bloquante"]
    sportifs = [s for s in salaries if s["moyen_deplacement"] in ("marche", "velo")]
    assert len(sportifs) == 68
    assert round(sum(s["salaire_brut_annuel"] for s in sportifs) * 0.05, 2) == 172482.5
    assert sum(1 for s in salaries if not s["sport_declare"]) == 66
