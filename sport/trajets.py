"""Contrôle des trajets déclarés sportifs : distance domicile-bureau par Google Maps, avec cache en base."""
import json
import os
import urllib.request
from typing import Protocol

from sport.base import connexion

ADRESSE_BUREAU = "1362 Av. des Platanes, 34970 Lattes"
# Seuls les trajets sportifs sont contrôlés : calculer ceux des automobilistes coûterait sans rien changer.
MODES_GOOGLE = {"marche": "WALK", "velo": "BICYCLE"}


class ClientDistance(Protocol):
    """Tout ce dont le contrôle a besoin. Les tests passent un faux client, sans réseau."""

    def distance_km(self, origine: str, destination: str, mode: str) -> float | None:
        """Distance de l'itinéraire, ou None si aucun itinéraire n'est trouvé."""


class GoogleMaps:
    """Routes API : la Distance Matrix historique n'est plus ouverte aux nouveaux projets Google depuis 2025."""

    URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

    def __init__(self, cle):
        self.cle = cle

    def distance_km(self, origine, destination, mode):
        corps = {"origin": {"address": origine}, "destination": {"address": destination},
                 "travelMode": MODES_GOOGLE[mode], "languageCode": "fr", "regionCode": "FR"}
        requete = urllib.request.Request(self.URL, data=json.dumps(corps).encode(), headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.cle,
            # Ne demander que la distance : Google facture selon les champs demandés.
            "X-Goog-FieldMask": "routes.distanceMeters",
        })
        with urllib.request.urlopen(requete, timeout=10) as reponse:
            routes = json.load(reponse).get("routes")
        return round(routes[0]["distanceMeters"] / 1000, 2) if routes else None


def client_depuis_env():
    """Sans clé, pas de client : la distance reste inconnue, elle n'est jamais estimée à la place."""
    cle = os.environ.get("GOOGLE_MAPS_API_KEY")
    return GoogleMaps(cle) if cle else None


def completer_cache(conn, client: ClientDistance | None):
    """Calcule les distances absentes du cache. Renvoie (calculées, restées inconnues)."""
    manquantes = conn.execute(
        """
        SELECT DISTINCT s.adresse, s.moyen_deplacement
        FROM rh.salaries s
        LEFT JOIN rh.distances_trajet d
               ON d.adresse = s.adresse AND d.mode = s.moyen_deplacement AND d.destination = %s
        WHERE s.source = 'officiel' AND s.moyen_deplacement IN ('marche', 'velo')
          AND s.adresse IS NOT NULL AND d.adresse IS NULL
        """,
        (ADRESSE_BUREAU,),
    ).fetchall()
    if client is None:
        return 0, len(manquantes)
    calculees = 0
    for adresse, mode in manquantes:
        try:
            km = client.distance_km(adresse, ADRESSE_BUREAU, mode)
        except OSError as erreur:  # réseau, clé refusée, quota : on n'enregistre rien, on réessaiera
            print(f"Google Maps indisponible ({erreur}) : distance laissée inconnue")
            continue
        # Même « aucun itinéraire » est gardé : la réponse a été payée, inutile de la redemander.
        conn.execute(
            "INSERT INTO rh.distances_trajet (adresse, destination, mode, distance_km) VALUES (%s, %s, %s, %s)",
            (adresse, ADRESSE_BUREAU, mode, km),
        )
        calculees += 1
    return calculees, len(manquantes) - calculees


def appliquer_cache(conn):
    """Recopie les distances du cache dans la fiche des vrais salariés ; sans distance connue : NULL."""
    conn.execute(
        """
        UPDATE rh.salaries s SET distance_domicile_km = (
            SELECT d.distance_km FROM rh.distances_trajet d
            WHERE d.adresse = s.adresse AND d.mode = s.moyen_deplacement AND d.destination = %s)
        WHERE s.source = 'officiel'
        """,
        (ADRESSE_BUREAU,),
    )


if __name__ == "__main__":
    client = client_depuis_env()
    with connexion() as conn:
        calculees, inconnues = completer_cache(conn, client)
        appliquer_cache(conn)
        ecarts = conn.execute(
            """SELECT id_salarie, moyen_deplacement, distance_domicile_km, distance_max_km, motif
               FROM rh.ecarts_trajet ORDER BY motif, id_salarie"""
        ).fetchall()
    if client is None:
        print("GOOGLE_MAPS_API_KEY vide : aucun appel, les distances inconnues restent « à vérifier ».")
    print(f"{calculees} distances calculées, {inconnues} inconnues, {len(ecarts)} écarts (vue rh.ecarts_trajet) :")
    for id_salarie, mode, distance, maximum, motif in ecarts:
        print(f"  salarié {id_salarie} ({mode}, {distance if distance is not None else '?'} km, max {maximum}) : {motif}")
