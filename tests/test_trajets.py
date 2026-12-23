"""Contrôle des trajets avec un faux client : aucun appel réseau, aucune adresse envoyée."""
import io
import json
from datetime import date

import pytest

from sport import trajets
from sport.calculer import calculer
from sport.trajets import ADRESSE_BUREAU, GoogleMaps, appliquer_cache, completer_cache


class FauxClient:
    def __init__(self, distances):
        self.distances = distances  # adresse -> km (None = pas d'itinéraire)
        self.appels = []

    def distance_km(self, origine, destination, mode):
        self.appels.append((origine, destination, mode))
        if self.distances[origine] == "panne":
            raise OSError("réseau coupé")
        return self.distances[origine]


def ajouter(conn, id_salarie, moyen, adresse):
    conn.execute(
        """INSERT INTO rh.salaries (id_salarie, nom, prenom, departement, salaire_brut_annuel,
                                    moyen_deplacement, adresse, source)
           VALUES (%s, 'TEST', 'Test', 'Test', 40000, %s, %s, 'officiel')""",
        (id_salarie, moyen, adresse),
    )


@pytest.fixture
def salaries(conn):
    ajouter(conn, 1, "marche", "1 rue A, 34000 Montpellier")
    ajouter(conn, 2, "velo", "2 rue B, 34000 Montpellier")
    ajouter(conn, 3, "velo", "3 rue C, 30900 Nîmes")
    ajouter(conn, 4, "voiture", "4 rue D, 34000 Montpellier")
    conn.execute("SET LOCAL ROLE pipeline")  # droits réels du pipeline
    return conn


def ecarts(conn):
    return conn.execute("SELECT id_salarie, motif FROM rh.ecarts_trajet ORDER BY 1").fetchall()


def test_sans_cle_aucun_appel_et_tout_a_verifier(salaries, monkeypatch):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    assert trajets.client_depuis_env() is None
    assert completer_cache(salaries, None) == (0, 3)  # la voiture n'est pas contrôlée
    appliquer_cache(salaries)
    assert [motif for _, motif in ecarts(salaries)] == ["distance inconnue, à vérifier"] * 3
    calculer(salaries, date(2026, 12, 23))
    assert salaries.execute(
        "SELECT count(*), sum(montant_prime) FROM rh.eligibilite WHERE statut_prime = 'a_verifier'"
    ).fetchone() == (3, 0)


def test_distances_cache_et_ecarts(salaries):
    client = FauxClient({"1 rue A, 34000 Montpellier": 16, "2 rue B, 34000 Montpellier": 25,
                         "3 rue C, 30900 Nîmes": None})
    assert completer_cache(salaries, client) == (3, 0)
    assert {mode for *_, mode in client.appels} == {"marche", "velo"}
    assert {destination for _, destination, _ in client.appels} == {ADRESSE_BUREAU}
    appliquer_cache(salaries)
    assert ecarts(salaries) == [(1, "trajet trop long pour ce mode"), (3, "distance inconnue, à vérifier")]

    # Relance : tout est en cache, Google n'est pas rappelé, même pour « aucun itinéraire ».
    assert completer_cache(salaries, FauxClient({})) == (0, 0)


def test_seuils_lus_en_base(salaries):
    completer_cache(salaries, FauxClient({"1 rue A, 34000 Montpellier": 16, "2 rue B, 34000 Montpellier": 25,
                                          "3 rue C, 30900 Nîmes": 26}))
    appliquer_cache(salaries)
    assert [i for i, _ in ecarts(salaries)] == [1, 3]
    salaries.execute("RESET ROLE")
    salaries.execute("UPDATE rh.parametres SET valeur = 20 WHERE cle = 'distance_max_marche_km'")
    assert [i for i, _ in ecarts(salaries)] == [3]


def test_panne_rien_en_cache(salaries):
    client = FauxClient({"1 rue A, 34000 Montpellier": "panne", "2 rue B, 34000 Montpellier": 5,
                         "3 rue C, 30900 Nîmes": 5})
    assert completer_cache(salaries, client) == (2, 1)
    assert completer_cache(salaries, client) == (0, 1)  # seule l'adresse en échec est retentée


def test_adresse_modifiee_distance_recalculee(salaries):
    completer_cache(salaries, FauxClient({"1 rue A, 34000 Montpellier": 3, "2 rue B, 34000 Montpellier": 5,
                                          "3 rue C, 30900 Nîmes": 5}))
    salaries.execute("UPDATE rh.salaries SET adresse = '9 rue Z, 34970 Lattes' WHERE id_salarie = 1")
    appliquer_cache(salaries)
    assert ecarts(salaries) == [(1, "distance inconnue, à vérifier")]  # l'ancienne distance ne sert plus


def test_client_google_sans_reseau(monkeypatch):
    """Vérifie la requête construite et la lecture de la réponse, avec un faux urlopen."""
    envoye = {}

    def faux_urlopen(requete, timeout):
        envoye.update(corps=json.loads(requete.data), entetes=dict(requete.header_items()))
        return io.BytesIO(json.dumps({"routes": [{"distanceMeters": 12345}]}).encode())

    monkeypatch.setattr(trajets.urllib.request, "urlopen", faux_urlopen)
    assert GoogleMaps("cle-test").distance_km("1 rue A", ADRESSE_BUREAU, "velo") == 12.35
    assert envoye["corps"]["travelMode"] == "BICYCLE"
    assert envoye["entetes"]["X-goog-fieldmask"] == "routes.distanceMeters"

    monkeypatch.setattr(trajets.urllib.request, "urlopen", lambda requete, timeout: io.BytesIO(b"{}"))
    assert GoogleMaps("cle-test").distance_km("1 rue A", ADRESSE_BUREAU, "marche") is None
