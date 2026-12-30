"""Vues du rapport : petits groupes protégés, totaux justes, aucune donnée nominative, effet visible d'un changement."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg
import pytest

from sport.calculer import calculer
from sport.chiffres_attendus import EURO, ecrire_valeur, rediger
from sport.recalculer import changer_taux

JOUR = date(2026, 12, 23)
MINI = 5
REGROUPES = "Départements regroupés"


def preparer(conn, effectifs, distance=5):
    """effectifs : {département: nombre de cyclistes}. Salaires tous différents, pour repérer un montant isolé."""
    numero = 0
    for departement, nb in effectifs.items():
        for _ in range(nb):
            numero += 1
            conn.execute("INSERT INTO rh.salaries VALUES (%s, 'TEST', 'Test', %s, %s, 'velo', %s, NULL, 'fictif')",
                         (numero, departement, 30000 + 137 * numero, distance))
    calculer(conn, JOUR)


def cout_vu_par_powerbi(conn):
    conn.execute("SET LOCAL ROLE powerbi")
    lignes = conn.execute("SELECT departement, nb_salaries, montant FROM bi.cout_primes").fetchall()
    conn.execute("RESET ROLE")
    return {departement: (nb, montant) for departement, nb, montant in lignes}


@pytest.mark.parametrize("statut, distance", [("Versée", 5), ("En attente", 40)])
@pytest.mark.parametrize("effectifs", [
    {"A": 1, "B": 6, "C": 8},        # un seul petit : il faut le fusionner avec un grand, sinon il se déduit du total
    {"A": 1, "B": 2, "C": 3, "D": 9},
    {"A": 4, "B": 5, "C": 5, "D": 5},
    {"A": 1, "B": 1, "C": 1, "D": 1, "E": 1},
    {"A": 1, "B": 30},
    {"A": 5, "B": 5},                # rien à protéger
    {"A": 5},
])
def test_aucun_petit_groupe_et_total_exact(conn, effectifs, statut, distance):
    preparer(conn, effectifs, distance)
    lignes = cout_vu_par_powerbi(conn)
    assert all(nb >= MINI for nb, _ in lignes.values())
    # Un petit département n'apparaît jamais sous son nom : la seule soustraction possible redonne la ligne fusionnée.
    assert not {d for d, nb in effectifs.items() if nb < MINI} & set(lignes)
    assert (REGROUPES in lignes) == (min(effectifs.values()) < MINI)
    vrai_total = conn.execute("SELECT sum(montant_prime + montant_en_attente) FROM rh.eligibilite").fetchone()[0]
    assert sum(montant for _, montant in lignes.values()) == vrai_total
    assert conn.execute("SELECT DISTINCT statut FROM bi.cout_primes").fetchall() == [(statut,)]


@pytest.mark.parametrize("effectifs", [{"A": 1}, {"A": 2, "B": 2}])
def test_trop_peu_de_beneficiaires_montant_vide(conn, effectifs):
    preparer(conn, effectifs)
    assert cout_vu_par_powerbi(conn) == {REGROUPES: (sum(effectifs.values()), None)}
    assert conn.execute("SELECT nb_primes, cout_primes_arrondi FROM bi.historique_indicateurs").fetchone() \
        == (sum(effectifs.values()), None)


def test_parametre_efface_la_protection_reste(conn):
    conn.execute("DELETE FROM rh.parametres WHERE cle = 'effectif_minimal'")
    preparer(conn, {"A": 1, "B": 6})
    assert set(cout_vu_par_powerbi(conn)) == {REGROUPES}


def test_historique_arrondi_dans_le_rapport_exact_pour_le_recalcul(conn):
    preparer(conn, {"A": 6})
    exact = conn.execute("SELECT cout_primes FROM rh.historique_indicateurs").fetchone()[0]
    arrondi = conn.execute("SELECT cout_primes_arrondi FROM bi.historique_indicateurs").fetchone()[0]
    assert exact % 1000 != 0 and arrondi == round(exact, -3)


def test_changement_de_taux_visible(conn):
    preparer(conn, {"A": 6, "B": 7})
    avant = cout_vu_par_powerbi(conn)
    changer_taux(conn, 7)
    calculer(conn, JOUR)
    apres = cout_vu_par_powerbi(conn)
    assert {d: montant for d, (_, montant) in apres.items()} \
        == {d: montant * Decimal("1.4") for d, (_, montant) in avant.items()}
    assert conn.execute("SELECT taux_applique FROM bi.historique_indicateurs").fetchone()[0] == Decimal("0.07")


def test_nouvelle_course_visible_sans_recalcul(conn):
    preparer(conn, {"A": 6})
    # Le lendemain du dernier calcul : elle doit quand même apparaître.
    debut = datetime.combine(JOUR + timedelta(days=1), datetime.min.time())
    conn.execute("""INSERT INTO sport.activites (id_salarie, date_debut, type_sport, distance_m, date_fin, source)
                    VALUES (1, %s, 'Course à pied', 10800, %s, 'reel')""", (debut, debut + timedelta(minutes=46)))
    conn.execute("SET LOCAL ROLE powerbi")
    assert conn.execute("SELECT departement, mois, distance_km, duree_min, origine FROM bi.pratique_sportive").fetchall() \
        == [("A", "2026-12", Decimal("10.8"), 46, "Saisie en direct")]


@pytest.mark.parametrize("nb, tranche, manquantes, jours", [
    (0, "Aucune", 15, 0), (4, "1 à 4", 11, 0), (14, "10 à 14", 1, 0), (15, "15 à 29", 0, 5), (60, "60 et plus", 0, 5)])
def test_tranches_d_activites(conn, nb, tranche, manquantes, jours):
    preparer(conn, {"A": 1})
    for i in range(nb):
        debut = datetime(2026, 6, 1) + timedelta(days=i)
        conn.execute("INSERT INTO sport.activites (id_salarie, date_debut, type_sport, date_fin) VALUES (1, %s, 'Yoga', %s)",
                     (debut, debut + timedelta(hours=1)))
    calculer(conn, JOUR)
    assert conn.execute("SELECT tranche, seances_manquantes, jours_bien_etre FROM bi.jours_bien_etre").fetchall() \
        == [(tranche, manquantes, jours)]


def test_ecart_de_trajet_sans_nom_ni_adresse(conn):
    preparer(conn, {"A": 1}, distance=40)
    curseur = conn.execute("SELECT * FROM bi.ecarts_trajet")
    assert {c.name for c in curseur.description} \
        == {"id_salarie", "departement", "mode", "distance_km", "distance_max_km", "motif"}
    assert len(curseur.fetchall()) == 1


def test_aucune_colonne_sensible_pour_powerbi(conn):
    colonnes = conn.execute(
        """SELECT c.table_schema, c.column_name FROM information_schema.columns c
           WHERE has_schema_privilege('powerbi', c.table_schema, 'USAGE')
             AND has_table_privilege('powerbi', format('%I.%I', c.table_schema, c.table_name), 'SELECT')
             AND c.table_schema NOT IN ('information_schema', 'pg_catalog')""").fetchall()
    assert {schema for schema, _ in colonnes} == {"bi"}
    interdites = ("nom", "prenom", "salaire", "adresse", "commentaire", "message", "montant_prime", "montant_en_attente")
    assert not [c for _, c in colonnes if c.startswith(interdites)]


@pytest.mark.parametrize("relation", ["rh.salaries", "rh.eligibilite", "rh.historique_indicateurs", "sport.activites",
                                      "sport.evenements", "suivi.etapes"])
def test_powerbi_n_a_que_les_vues(conn, relation):
    conn.execute("SET LOCAL ROLE powerbi")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(f"SELECT * FROM {relation}")


def test_chiffres_attendus_avec_le_role_du_rapport(conn):
    preparer(conn, {"A": 1, "B": 6})
    conn.execute("SET LOCAL ROLE powerbi")
    texte = rediger(conn, datetime(2026, 12, 23, 9))
    vrai_total = sum(Decimal(30000 + 137 * n) for n in range(1, 8)) * Decimal("0.05")
    assert f"| Prime versée | {ecrire_valeur(vrai_total, EURO)} |" in texte
    assert "| Taux de prime | 5,0 % |" in texte and REGROUPES in texte


def test_repartition_des_trajets(conn):
    preparer(conn, {"A": 6}, distance=16)
    conn.execute("UPDATE rh.salaries SET distance_domicile_km = NULL WHERE id_salarie = 1")
    conn.execute("UPDATE rh.salaries SET distance_domicile_km = 25 WHERE id_salarie = 2")
    assert conn.execute("SELECT mode, tranche, nb_salaries FROM bi.trajets ORDER BY ordre_tranche").fetchall() \
        == [("Vélo", "15 à 25 km", 5), ("Vélo", "Inconnue", 1)]


@pytest.mark.parametrize("etape, message, attendu", [
    ("controler", "ValueError : 1 contrôle(s) de données KO : activites : futur", "Règle non respectée : futur"),
    ("charger", "ValueError : could not convert string to float: 'DUPONT'", "Erreur technique, détail dans Kestra"),
    ("controler", "UniqueViolation : DUPONT", "Erreur technique, détail dans Kestra"),
])
def test_cause_d_echec_sans_donnee_rh(conn, etape, message, attendu):
    conn.execute("INSERT INTO suivi.etapes (flux, etape, etat, message) VALUES ('test', %s, 'echouee', %s)", (etape, message))
    assert conn.execute("SELECT resultat FROM bi.suivi_etapes WHERE flux = 'test'").fetchall() == [(attendu,)]
