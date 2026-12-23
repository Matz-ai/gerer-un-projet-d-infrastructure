"""Rédaction des messages Slack et rejet des événements illisibles (sans base ni Redpanda)."""
import json

import pytest

from sport.messages import distance_lisible, duree_lisible, lire_evenement, rediger


def evenement(**changements):
    contenu = {"id_activite": 1, "prenom": "Juliette", "nom": "Mendes", "type_sport": "Course à pied",
               "distance_m": 10800, "date_debut": "2026-12-23T09:00:00", "date_fin": "2026-12-23T09:46:00",
               "commentaire": None, **changements}
    return json.dumps(contenu).encode()


def test_exemple_de_la_note_de_cadrage():
    assert rediger(lire_evenement(evenement(id_activite=2))) == \
        "Bravo Juliette Mendes ! Tu viens de courir 10,8 km en 46 min ! Quelle énergie ! 🔥"


@pytest.mark.parametrize("metres, texte", [(800, "800 m"), (1000, "1 km"), (10879, "10,9 km")])
def test_distance(metres, texte):
    assert distance_lisible(metres) == texte


@pytest.mark.parametrize("secondes, texte", [(2760, "46 min"), (4617, "1 h 17"), (17546, "4 h 52")])
def test_duree(secondes, texte):
    assert duree_lisible(secondes) == texte


def test_messages_varies_selon_le_sport_et_l_activite():
    textes = {rediger(lire_evenement(evenement(id_activite=i, type_sport=s)))
              for i in (1, 2) for s in ("Course à pied", "Vélo", "Randonnée", "Natation")}
    assert len(textes) == 8


@pytest.mark.parametrize("sport", ["Escalade", "Yoga", "Course à pied", "Badminton"])
def test_sans_distance(sport):
    texte = rediger(lire_evenement(evenement(type_sport=sport, distance_m=None)))
    assert "Juliette Mendes" in texte and "46 min" in texte and "km" not in texte


def test_commentaire_cite_et_neutralise():
    texte = rediger(lire_evenement(evenement(commentaire="Top <!channel> & co")))
    assert texte.endswith("(« Top &lt;!channel&gt; &amp; co »)")


@pytest.mark.parametrize("brut", [
    b"pas du json",
    b"\xff\xfe",
    b"[1, 2]",
    evenement(prenom=None),
    evenement(id_activite="1"),
    evenement(distance_m=-5),
    evenement(date_debut="hier"),
    evenement(date_fin="2026-12-23T08:00:00"),
])
def test_evenement_illisible(brut):
    with pytest.raises(ValueError):
        lire_evenement(brut)
