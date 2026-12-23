"""Charge les salariés FICTIFS : jeu des tests, sans aucune donnée personnelle réelle."""
import csv
from pathlib import Path

from sport.base import connexion

FICHIER = Path(__file__).parent.parent / "data" / "fictif" / "salaries_fictifs.csv"


def lire(fichier=FICHIER):
    with open(fichier, encoding="utf-8") as f:
        # Une case vide devient NULL : « inconnu » n'est pas « zéro ».
        return [{cle: valeur or None for cle, valeur in ligne.items()} for ligne in csv.DictReader(f)]


def charger(conn, salaries):
    # ON CONFLICT : relancer met à jour les salariés au lieu de les dupliquer.
    conn.cursor().executemany(
        """
        INSERT INTO rh.salaries VALUES (
            %(id_salarie)s, %(nom)s, %(prenom)s, %(departement)s, %(salaire_brut_annuel)s,
            %(moyen_deplacement)s, %(distance_domicile_km)s, %(sport_declare)s, 'fictif')
        ON CONFLICT (id_salarie) DO UPDATE SET
            nom = EXCLUDED.nom, prenom = EXCLUDED.prenom, departement = EXCLUDED.departement,
            salaire_brut_annuel = EXCLUDED.salaire_brut_annuel,
            moyen_deplacement = EXCLUDED.moyen_deplacement,
            distance_domicile_km = EXCLUDED.distance_domicile_km,
            sport_declare = EXCLUDED.sport_declare, source = EXCLUDED.source
        """,
        salaries,
    )


if __name__ == "__main__":
    salaries = lire()
    with connexion() as conn:  # valide la transaction à la sortie, annule tout en cas d'erreur
        charger(conn, salaries)
    print(f"{len(salaries)} salariés fictifs chargés")
