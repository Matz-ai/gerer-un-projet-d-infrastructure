"""Démo : enregistre une activité qui vient de se terminer, puis recalcule les journées bien-être."""
import argparse
from datetime import date, datetime, timedelta

from sport.base import connexion
from sport.calculer import calculer


def ajouter(conn, id_salarie, sport, distance_km, minutes, commentaire, fin=None):
    # source 'reel' (valeur par défaut) : c'est elle qui déclenche l'événement Slack, pas la simulation.
    fin = fin or datetime.now().replace(microsecond=0)
    return conn.execute(
        """INSERT INTO sport.activites (id_salarie, date_debut, type_sport, distance_m, date_fin, commentaire)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id_activite""",
        (id_salarie, fin - timedelta(minutes=minutes), sport,
         round(distance_km * 1000) if distance_km is not None else None, fin, commentaire),
    ).fetchone()[0]


def bilan(conn, id_salarie, jour):
    return conn.execute(
        "SELECT nb_activites, jours_bien_etre FROM rh.eligibilite WHERE id_salarie = %s AND date_reference = %s",
        (id_salarie, jour),
    ).fetchone()


def saisir(conn, id_salarie, sport, distance_km, minutes, commentaire):
    """Une seule transaction : l'activité, son événement Slack et le nouveau calcul existent ensemble ou pas du tout.
    Renvoie (id_activite, bilan avant, bilan après)."""
    aujourd_hui = date.today()
    calculer(conn, aujourd_hui)
    avant = bilan(conn, id_salarie, aujourd_hui)
    if avant is None:
        raise SystemExit(f"Salarié {id_salarie} inconnu")
    id_activite = ajouter(conn, id_salarie, sport, distance_km, minutes, commentaire)
    calculer(conn, aujourd_hui)
    return id_activite, avant, bilan(conn, id_salarie, aujourd_hui)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("salarie", type=int, help="identifiant du salarié")
    parser.add_argument("--sport", default="Course à pied")
    parser.add_argument("--km", type=float, help="distance en km (rien pour escalade, yoga...)")
    parser.add_argument("--minutes", type=int, default=45, help="durée de l'activité")
    parser.add_argument("--commentaire")
    args = parser.parse_args()
    with connexion() as conn:
        id_activite, avant, apres = saisir(conn, args.salarie, args.sport, args.km, args.minutes, args.commentaire)
    print(f"Activité {id_activite} enregistrée à {datetime.now():%H:%M:%S}. Salarié {args.salarie}, 12 derniers mois : "
          f"{avant[0]} -> {apres[0]} activités, {avant[1]} -> {apres[1]} jours bien-être.")
