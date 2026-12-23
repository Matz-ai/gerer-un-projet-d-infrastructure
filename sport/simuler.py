"""Simule 12 mois d'activités façon Strava pour les salariés en base."""
import argparse
import random
from datetime import date, datetime, time, timedelta

from sport.base import connexion

GRAINE = 42

# Sport -> (distance min, max en km), (vitesse min, max en km/h). None = la distance n'a pas de sens.
# Couvre tous les sports du fichier sportif reçu, plus Vélo et Yoga pour les séances « autre sport ».
SPORTS = {
    "Course à pied": ((3, 18), (8, 14)),
    "Vélo": ((8, 70), (15, 30)),
    "Randonnée": ((5, 22), (3, 5)),
    "Natation": ((0.5, 3), (1.5, 3.5)),
    "Triathlon": ((25, 60), (15, 25)),  # sprint à olympique, vitesse moyenne des trois épreuves
    "Voile": ((5, 30), (5, 15)),
    "Équitation": ((5, 25), (6, 15)),
    "Escalade": None,
    "Tennis": None,
    "Tennis de table": None,
    "Badminton": None,
    "Football": None,
    "Rugby": None,
    "Basketball": None,
    "Judo": None,
    "Boxe": None,
    "Yoga": None,
}
COMMENTAIRES = [None, None, None, "Belle séance !", "Reprise en douceur", "Un peu de vent aujourd'hui"]


def un_an_avant(jour):
    # Le 29 février n'existe pas l'année précédente : on prend le 28.
    try:
        return jour.replace(year=jour.year - 1)
    except ValueError:
        return jour.replace(year=jour.year - 1, day=28)


def simuler(salaries, date_reference, graine=GRAINE):
    """salaries : liste de (id_salarie, sport_declare). Même graine et même date = mêmes activités."""
    hasard = random.Random(graine)
    premier_jour = un_an_avant(date_reference)
    nb_jours = (date_reference - premier_jour).days  # s'arrête la veille : aucune activité future
    activites = []
    for id_salarie, sport_declare in salaries:
        # Sans sport déclaré, aucune activité : en inventer donnerait des journées bien-être
        # à des salariés qui n'ont rien déclaré. Une vraie activité (lot 3) reste possible.
        if not sport_declare:
            continue
        nb = hasard.randint(20, 150)
        # Jours tirés sans remise : une activité par jour au plus, donc pas de chevauchement.
        for decalage in sorted(hasard.sample(range(nb_jours), nb)):
            # 80 % des séances dans le sport déclaré, le reste au hasard.
            if sport_declare in SPORTS and hasard.random() < 0.8:
                sport = sport_declare
            else:
                sport = hasard.choice(list(SPORTS))
            debut = datetime.combine(
                premier_jour + timedelta(days=decalage), time(hasard.randint(7, 18), hasard.randint(0, 59))
            )
            if SPORTS[sport] is None:
                distance_m, minutes = None, hasard.randint(45, 120)
            else:
                # La durée découle de la distance et de la vitesse : le trio reste toujours cohérent.
                distances, vitesses = SPORTS[sport]
                km = hasard.uniform(*distances)
                distance_m, minutes = round(km * 1000), km / hasard.uniform(*vitesses) * 60
            fin = debut + timedelta(seconds=round(minutes * 60))
            activites.append((id_salarie, debut, sport, distance_m, fin, hasard.choice(COMMENTAIRES)))
    return activites


def enregistrer(conn, activites):
    # On remplace la simulation précédente, sans toucher aux activités réelles du lot 3.
    conn.execute("DELETE FROM sport.activites WHERE source = 'simulation'")
    conn.cursor().executemany(
        """
        INSERT INTO sport.activites
            (id_salarie, date_debut, type_sport, distance_m, date_fin, commentaire, source)
        VALUES (%s, %s, %s, %s, %s, %s, 'simulation')
        """,
        activites,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="fin de période (AAAA-MM-JJ)")
    date_reference = parser.parse_args().date
    with connexion() as conn:
        # ORDER BY : sans ordre fixe, la graine ne suffirait pas à reproduire le même résultat.
        salaries = conn.execute("SELECT id_salarie, sport_declare FROM rh.salaries ORDER BY id_salarie").fetchall()
        activites = simuler(salaries, date_reference)
        enregistrer(conn, activites)
    print(f"{len(activites)} activités simulées pour {len(salaries)} salariés")
