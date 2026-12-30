import pytest

from sport.base import connexion


@pytest.fixture
def conn():
    """Vraie base, mais transaction annulée à la fin : les tests ne laissent aucune trace."""
    connexion_admin = connexion("admin")
    connexion_admin.execute("DELETE FROM rh.eligibilite")
    connexion_admin.execute("DELETE FROM sport.activites")
    connexion_admin.execute("DELETE FROM rh.salaries")
    connexion_admin.execute("DELETE FROM rh.distances_trajet")
    connexion_admin.execute("DELETE FROM rh.anomalies_chargement")
    # Valeurs de la consigne, même si quelqu'un a changé les paramètres entre-temps.
    connexion_admin.cursor().executemany(
        "UPDATE rh.parametres SET valeur = %s WHERE cle = %s",
        [(0.05, "taux_prime"), (15, "seuil_activites"), (5, "jours_bien_etre"),
         (15, "distance_max_marche_km"), (25, "distance_max_velo_km"), (5, "effectif_minimal")],
    )
    yield connexion_admin
    connexion_admin.rollback()
    connexion_admin.close()
