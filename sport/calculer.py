"""Calcule la prime sportive et les journées bien-être sur les 12 mois finissant à une date."""
import argparse
from datetime import date

from sport.base import connexion

CALCUL = """
INSERT INTO rh.eligibilite
    (id_salarie, date_reference, statut_prime, taux_applique, montant_prime, nb_activites, jours_bien_etre,
     montant_en_attente)
WITH activites AS (
    SELECT id_salarie, count(*) AS nb
    FROM sport.activites
    WHERE date_debut >= %(date)s::date - interval '1 year' + interval '1 day'
      AND date_debut <  %(date)s::date + interval '1 day'
    GROUP BY id_salarie
),
statuts AS (
    SELECT s.id_salarie, s.salaire_brut_annuel,
           coalesce(a.nb, 0) AS nb,  -- un salarié sans activité doit quand même apparaître
           CASE
               WHEN s.moyen_deplacement NOT IN ('marche', 'velo') THEN 'non_concerne'
               WHEN s.moyen_deplacement = 'marche'
                    AND s.distance_domicile_km <= %(distance_max_marche_km)s THEN 'accordee'
               WHEN s.moyen_deplacement = 'velo'
                    AND s.distance_domicile_km <= %(distance_max_velo_km)s THEN 'accordee'
               ELSE 'a_verifier'  -- trop loin, ou distance inconnue : les RH tranchent
           END AS statut
    FROM rh.salaries s LEFT JOIN activites a USING (id_salarie)
)
SELECT id_salarie, %(date)s::date, statut, %(taux_prime)s,
       CASE WHEN statut = 'accordee' THEN round(salaire_brut_annuel * %(taux_prime)s, 2) ELSE 0 END,
       nb,
       CASE WHEN nb >= %(seuil_activites)s THEN %(jours_bien_etre)s ELSE 0 END,
       -- Pas versé : ce que coûterait le trajet si les RH le validaient.
       CASE WHEN statut = 'a_verifier' THEN round(salaire_brut_annuel * %(taux_prime)s, 2) ELSE 0 END
FROM statuts
"""


def calculer(conn, date_reference):
    # Un seul calcul à la fois : une activité saisie pendant le calcul planifié attend son tour au lieu d'échouer.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('calcul'))")
    # Un paramètre absent de la base fait échouer la requête, au lieu de donner un résultat faux.
    parametres = dict(conn.execute("SELECT cle, valeur FROM rh.parametres").fetchall())
    # Supprimer puis réinsérer dans la même transaction : pas de doublon, jamais de table à moitié remplie.
    conn.execute("DELETE FROM rh.eligibilite WHERE date_reference = %s", (date_reference,))
    return conn.execute(CALCUL, {**parametres, "date": date_reference}).rowcount


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="fin de période (AAAA-MM-JJ)")
    date_reference = parser.parse_args().date
    with connexion() as conn:
        nb = calculer(conn, date_reference)
        cout, jours, ecarts = conn.execute(
            """SELECT sum(montant_prime), sum(jours_bien_etre), count(*) FILTER (WHERE statut_prime = 'a_verifier')
               FROM rh.eligibilite WHERE date_reference = %s""",
            (date_reference,),
        ).fetchone()
    print(f"{nb} salariés évalués : {cout} EUR de primes, {jours} jours bien-être, {ecarts} trajets à vérifier")
