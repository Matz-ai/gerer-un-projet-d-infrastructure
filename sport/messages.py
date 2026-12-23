"""Lecture des événements et rédaction des messages Slack, dans le ton de la note de cadrage."""
import json
from datetime import datetime

# Plusieurs tournures par sport pour éviter un fil répétitif. Sans {distance} : sports où elle n'a pas de sens.
MODELES = {
    "Course à pied": ["Bravo {nom} ! Tu viens de courir {distance} en {duree} ! Quelle énergie ! 🔥",
                      "Belle foulée {nom} : {distance} avalés en {duree}, chapeau ! 👟"],
    "Vélo": ["Magnifique {nom} ! {distance} à vélo en {duree}, les mollets s'en souviendront ! 🚴",
             "En selle {nom} ! Une sortie vélo de {distance} bouclée en {duree}. 🚲"],
    "Randonnée": ["Magnifique {nom} ! Une randonnée de {distance} terminée en {duree} et un nouveau spot à découvrir ! 🥾",
                  "Bravo {nom} ! {distance} de randonnée en {duree}, de quoi se remplir les yeux. ⛰️"],
    "Natation": ["Splendide {nom} ! {distance} de natation en {duree}, tu fends l'eau ! 🏊",
                 "Plouf ! {nom} vient de nager {distance} en {duree}. Bravo ! 🌊"],
    "Escalade": ["Chapeau {nom} ! {duree} d'escalade, toujours plus haut ! 🧗",
                 "{nom} a passé {duree} sur le mur d'escalade. Belle grimpe ! 🪨"],
    "Tennis": ["Jeu, set et match {nom} ! {duree} de tennis au compteur. 🎾",
               "Bravo {nom} ! {duree} de tennis, le revers progresse ! 🎾"],
    "Yoga": ["Bravo {nom} ! {duree} de yoga, corps et esprit au top. 🧘",
             "Namasté {nom} : {duree} de yoga pour bien finir la journée. 🧘"],
}
# Sport inconnu (vrais fichiers du lot 2) ou distance manquante : une tournure neutre.
AVEC_DISTANCE = "Bravo {nom} ! {distance} de {sport} en {duree}, continue comme ça ! 💪"
SANS_DISTANCE = "Bravo {nom} ! {duree} de {sport} au compteur, continue comme ça ! 💪"

# Champs obligatoires et leur type. Rien d'autre n'est lu : ni salaire ni adresse ne peuvent passer.
CHAMPS = {"id_activite": int, "prenom": str, "nom": str, "type_sport": str, "date_debut": str, "date_fin": str}


def lire_evenement(brut):
    """Décode un message Redpanda ; ValueError s'il est illisible, pour le mettre de côté."""
    evenement = json.loads(brut)  # JSON ou UTF-8 invalide : ValueError
    if not isinstance(evenement, dict):
        raise ValueError("l'événement n'est pas un objet JSON")
    for champ, type_attendu in CHAMPS.items():
        if not isinstance(evenement.get(champ), type_attendu):
            raise ValueError(f"champ « {champ} » manquant ou invalide")
    distance, commentaire = evenement.get("distance_m"), evenement.get("commentaire")
    if distance is not None and (not isinstance(distance, int) or distance < 0):
        raise ValueError("distance invalide")
    if commentaire is not None and not isinstance(commentaire, str):
        raise ValueError("commentaire invalide")
    debut, fin = datetime.fromisoformat(evenement["date_debut"]), datetime.fromisoformat(evenement["date_fin"])
    if fin <= debut:
        raise ValueError("la fin précède le début")
    return {**evenement, "duree_s": (fin - debut).total_seconds()}


def distance_lisible(metres):
    if metres < 1000:
        return f"{metres} m"
    return f"{metres / 1000:.1f} km".replace(".0 km", " km").replace(".", ",")  # 10,8 km comme en français


def duree_lisible(secondes):
    heures, minutes = divmod(round(secondes / 60), 60)
    return f"{heures} h {minutes:02d}" if heures else f"{minutes} min"


def echapper(texte):
    # Slack interprète < > & : sans échappement, un commentaire « <!channel> » alerterait toute l'équipe.
    return texte.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rediger(evenement):
    sport, distance = evenement["type_sport"], evenement.get("distance_m")
    modeles = [m for m in MODELES.get(sport, []) if distance is not None or "{distance}" not in m]
    if not modeles:
        modeles = [AVEC_DISTANCE if distance is not None else SANS_DISTANCE]
    # Choix fixé par l'identifiant : le même événement donne toujours le même texte (tests, doublons).
    texte = modeles[evenement["id_activite"] % len(modeles)].format(
        nom=echapper(f"{evenement['prenom']} {evenement['nom']}"),
        sport=echapper(sport.lower()),
        distance=distance_lisible(distance) if distance is not None else "",
        duree=duree_lisible(evenement["duree_s"]),
    )
    if evenement.get("commentaire"):
        texte += f" (« {echapper(evenement['commentaire'][:300])} »)"
    return texte
