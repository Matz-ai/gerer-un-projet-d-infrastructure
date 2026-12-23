"""Règles métier, vérifiées sur la vraie base avec le rôle limité « pipeline »."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg
import pytest

from sport.calculer import calculer

JOUR = date(2026, 12, 23)


def ajouter_salarie(conn, moyen="voiture", distance=10, id_salarie=1):
    conn.execute(
        "INSERT INTO rh.salaries VALUES (%s, 'TEST', 'Test', 'Test', 40000, %s, %s, NULL, 'fictif')",
        (id_salarie, moyen, distance),
    )


def ajouter_activite(conn, debut):
    conn.execute(
        "INSERT INTO sport.activites (id_salarie, date_debut, type_sport, date_fin) VALUES (1, %s, 'Yoga', %s)",
        (debut, debut + timedelta(hours=1)),
    )


def resultat(conn):
    conn.execute("SET LOCAL ROLE pipeline")
    calculer(conn, JOUR)
    conn.execute("RESET ROLE")
    return conn.execute(
        "SELECT statut_prime, montant_prime, nb_activites, jours_bien_etre FROM rh.eligibilite"
    ).fetchone()


@pytest.mark.parametrize("nb, jours", [(0, 0), (14, 0), (15, 5), (16, 5)])
def test_seuil_activites(conn, nb, jours):
    ajouter_salarie(conn)
    for i in range(nb):
        ajouter_activite(conn, datetime(2026, 6, 1 + i, 18))
    assert resultat(conn)[2:] == (nb, jours)


@pytest.mark.parametrize("moyen, distance, statut, montant", [
    ("marche", 15, "accordee", 2000),
    ("marche", 15.01, "a_verifier", 0),
    ("velo", 25, "accordee", 2000),
    ("velo", 25.01, "a_verifier", 0),
    ("velo", None, "a_verifier", 0),
    ("voiture", 5, "non_concerne", 0),
    ("transports", 5, "non_concerne", 0),
])
def test_prime_et_distance(conn, moyen, distance, statut, montant):
    ajouter_salarie(conn, moyen, distance)
    assert resultat(conn)[:2] == (statut, montant)


def test_bornes_des_12_mois(conn):
    ajouter_salarie(conn)
    ajouter_activite(conn, datetime(2025, 12, 23, 23, 59))  # trop ancienne
    ajouter_activite(conn, datetime(2025, 12, 24, 0, 0))    # premier jour compté
    ajouter_activite(conn, datetime(2026, 12, 23, 23, 59))  # dernier jour compté
    ajouter_activite(conn, datetime(2026, 12, 24, 0, 0))    # future
    assert resultat(conn)[2] == 2


def test_changement_de_taux_puis_relance(conn):
    ajouter_salarie(conn, "velo")
    assert resultat(conn)[1] == 2000
    conn.execute("UPDATE rh.parametres SET valeur = 0.07 WHERE cle = 'taux_prime'")
    assert resultat(conn)[1] == 2800
    assert conn.execute("SELECT count(*), max(taux_applique) FROM rh.eligibilite").fetchone() == (1, Decimal("0.07"))


def test_relance_identique_sans_doublon(conn):
    ajouter_salarie(conn, "velo")
    ajouter_salarie(conn, "voiture", id_salarie=2)
    lire = "SELECT id_salarie, statut_prime, montant_prime, jours_bien_etre FROM rh.eligibilite ORDER BY 1"
    resultat(conn)
    premier = conn.execute(lire).fetchall()
    resultat(conn)
    assert len(premier) == 2
    assert conn.execute(lire).fetchall() == premier


@pytest.mark.parametrize("role, requete", [
    ("powerbi", "SELECT * FROM rh.salaries"),
    ("powerbi", "SELECT * FROM rh.eligibilite"),
    ("powerbi", "SELECT * FROM sport.activites"),
    ("powerbi", "DELETE FROM bi.activites"),
    ("pipeline", "UPDATE rh.parametres SET valeur = 1"),
    ("pipeline", "DROP TABLE rh.salaries"),
])
def test_acces_refuse(conn, role, requete):
    conn.execute(f"SET LOCAL ROLE {role}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(requete)


def test_powerbi_lit_les_vues_sans_colonne_sensible(conn):
    conn.execute("SET LOCAL ROLE powerbi")
    colonnes = set()
    for vue in ("salaries", "activites", "eligibilite", "cout_par_departement"):
        colonnes |= {c.name for c in conn.execute(f"SELECT * FROM bi.{vue}").description}
    assert not colonnes & {"nom", "prenom", "salaire_brut_annuel", "montant_prime", "commentaire"}
