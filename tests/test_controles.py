"""Tests de données Soda : chaque défaut glissé en base fait tomber le bon contrôle, et lui seul."""
import os

import pytest
from soda_core.common.data_source_impl import DataSourceImpl
from soda_core.common.yaml import DataSourceYamlSource
from soda_postgres.common.data_sources.postgres_data_source_connection import PostgresDataSourceConnection

from sport.calculer import calculer
from sport.controler import CONTRATS, DOSSIER, controler, verifier
from tests.test_calcul import JOUR

VOLUME = "au moins 1000 activités"


@pytest.fixture
def base(conn, monkeypatch):
    """120 salariés et 1200 activités corrects, déjà calculés. Rien n'est validé en base."""
    monkeypatch.setenv("POSTGRES_PORT", os.environ.get("POSTGRES_PORT", "5433"))
    conn.execute("""INSERT INTO rh.salaries (id_salarie, nom, prenom, departement, salaire_brut_annuel, moyen_deplacement,
                                             distance_domicile_km, source)
                    SELECT i, 'TEST', 'Test', 'Test', 40000, 'velo', 5, 'fictif' FROM generate_series(1, 120) i""")
    conn.execute("""INSERT INTO sport.activites (id_salarie, date_debut, type_sport, distance_m, date_fin, source)
                    SELECT s, timestamp '2026-06-01 18:00' + j * interval '1 day', 'Course à pied', 8000,
                           timestamp '2026-06-01 19:00' + j * interval '1 day', 'simulation'
                    FROM generate_series(1, 120) s, generate_series(1, 10) j""")
    calculer(conn, JOUR)
    return conn


def source(conn):
    """Donne à Soda la connexion du test : il voit les données non validées, que l'annulation effacera."""
    impl = DataSourceImpl.from_yaml_source(DataSourceYamlSource.from_file_path(str(DOSSIER / "base.yml")))
    impl.data_source_connection = PostgresDataSourceConnection("base", impl.data_source_model.connection_properties)
    impl.data_source_connection.connection.close()
    impl.data_source_connection.connection = conn
    return {"data_sources": [impl]}


def ko(conn):
    return {nom for contrat in CONTRATS for nom, etat in verifier(contrat, **source(conn)) if etat != "PASSED"}


def test_donnees_saines(base):
    assert controler(**source(base)) == 22


@pytest.mark.parametrize("defaut, controle", [
    ("DELETE FROM sport.activites WHERE id_salarie > 90", VOLUME),
    ("UPDATE sport.activites SET date_debut = '2026-06-10 18:00', date_fin = '2026-06-10 19:00' "
     "WHERE id_salarie = 1 AND date_debut < '2026-06-04'", "pas deux activités au même moment pour un salarié"),
    ("UPDATE sport.activites SET date_fin = date_debut + interval '25 hours' WHERE id_salarie = 1",
     "fin après le début, en 24 h au plus"),
    ("UPDATE sport.activites SET date_debut = localtimestamp + interval '2 days', "
     "date_fin = localtimestamp + interval '2 days 1 hour' WHERE id_salarie = 1 AND date_debut < '2026-06-03'",
     "aucune activité dans le futur"),
    ("UPDATE sport.activites SET distance_m = 101000 WHERE id_salarie = 1", "vitesse plausible (100 km/h au plus)"),
    # La base refuse déjà ces deux défauts : le contrôle reste le filet si une contrainte était retirée.
    ("ALTER TABLE sport.activites DROP CONSTRAINT activites_distance_m_check;"
     "UPDATE sport.activites SET distance_m = -1 WHERE id_salarie = 1", "distance non négative"),
    ("ALTER TABLE sport.activites DROP CONSTRAINT activites_id_salarie_fkey;"
     "UPDATE sport.activites SET id_salarie = 999 WHERE id_salarie = 1", "salarié connu du fichier RH"),
    ("UPDATE rh.parametres SET valeur = 0.07 WHERE cle = 'taux_prime'", "taux appliqué égal au taux en vigueur"),
    ("DELETE FROM rh.eligibilite WHERE id_salarie = 1", "chaque salarié a un résultat au dernier calcul"),
    ("UPDATE rh.eligibilite SET statut_prime = 'a_verifier' WHERE id_salarie = 1",
     "prime versée seulement si le trajet est validé"),
    ("UPDATE rh.salaries SET salaire_brut_annuel = 9999999 WHERE id_salarie = 1",
     "salaire plausible (au plus 1 M€, jamais nul)"),
])
def test_un_defaut_un_ko(base, defaut, controle):
    base.execute(defaut)
    assert ko(base) == {controle}


def test_un_ko_fait_echouer_le_controle(base):
    base.execute("DELETE FROM sport.activites WHERE id_salarie > 90")
    with pytest.raises(ValueError, match=VOLUME):
        controler(**source(base))


def test_statistiques_d_usage_coupees():
    assert os.environ["SODA_CORE_TELEMETRY_ENABLED"] == "false"
