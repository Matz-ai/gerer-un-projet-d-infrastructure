"""Qualité des données simulées."""
from datetime import date, datetime, timedelta

import psycopg
import pytest

from sport.charger_salaries import charger, lire
from sport.simuler import SPORTS, enregistrer, simuler

JOUR = date(2026, 12, 23)
SALARIES = [(int(s["id_salarie"]), s["sport_declare"]) for s in lire()]
ACTIVITES = simuler(SALARIES, JOUR)


def test_volume_et_graine():
    assert len(ACTIVITES) >= 2000
    assert simuler(SALARIES, JOUR) == ACTIVITES
    assert simuler(SALARIES, JOUR, graine=1) != ACTIVITES


def test_dates_dans_les_12_mois():
    for _, debut, _, _, fin, _ in ACTIVITES:
        assert datetime(2025, 12, 23) <= debut < fin < datetime(2026, 12, 23)


def test_29_fevrier():
    assert simuler(SALARIES, date(2028, 2, 29))


def test_distances_et_vitesses():
    # Bornes écrites ici à la main, pour ne pas vérifier le simulateur avec ses propres réglages.
    vitesse_max = {"Course à pied": 15, "Vélo": 35, "Randonnée": 6, "Natation": 5,
                   "Triathlon": 30, "Voile": 20, "Équitation": 20}
    for _, debut, sport, distance_m, fin, _ in ACTIVITES:
        if sport not in vitesse_max:
            assert distance_m is None
        else:
            assert distance_m > 0
            assert 1 <= distance_m / 1000 / ((fin - debut) / timedelta(hours=1)) <= vitesse_max[sport]


def test_sans_sport_declare_aucune_activite():
    sans_sport = {id_salarie for id_salarie, sport in SALARIES if not sport}
    assert sans_sport
    assert not {id_salarie for id_salarie, *_ in ACTIVITES} & sans_sport


def test_sports_du_fichier_connus():
    assert {sport for _, sport in SALARIES if sport} <= set(SPORTS)


def test_rechargement_sans_doublon(conn):
    for _ in range(2):
        charger(conn, lire())
        enregistrer(conn, ACTIVITES)
    assert conn.execute("SELECT count(*) FROM rh.salaries").fetchone()[0] == len(SALARIES)
    assert conn.execute("SELECT count(*) FROM sport.activites").fetchone()[0] == len(ACTIVITES)


@pytest.mark.parametrize("distance, duree", [(-1, 1), (1000, -1)])
def test_la_base_refuse_les_valeurs_invalides(conn, distance, duree):
    charger(conn, lire())
    debut = datetime(2026, 6, 1, 18)
    with pytest.raises(psycopg.errors.CheckViolation):
        enregistrer(conn, [(90001, debut, "Vélo", distance, debut + timedelta(hours=duree), None)])
