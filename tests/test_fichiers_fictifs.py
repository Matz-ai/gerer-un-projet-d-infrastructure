"""Fichiers fictifs et chiffres de départ de la démo."""
from collections import Counter
from datetime import date, timedelta

from sport.charger_fichiers import controler, lire_excel
from sport.fichiers_fictifs import ecrire
from sport.simuler import simuler, un_an_avant


def test_fichiers_fictifs_acceptes_par_le_chargement(tmp_path):
    assert ecrire(tmp_path) == 120
    salaries, anomalies = controler(lire_excel(tmp_path / "donnees_rh.xlsx"),
                                    lire_excel(tmp_path / "donnees_sportives.xlsx"))
    assert (len(salaries), anomalies) == (120, [])
    assert all(s["nom"].startswith("FICTIF-") and "Fictive" in s["adresse"] for s in salaries)


def test_les_chiffres_du_support_ne_dependent_pas_du_jour():
    def totaux(jour):
        activites = [a for a in simuler([(1, "Tennis"), (2, "Vélo"), (3, None)], jour) if a[1].date() > un_an_avant(jour)]
        return Counter((a[0], a[2], a[3]) for a in activites)
    assert totaux(date(2026, 12, 30)) == totaux(date(2026, 12, 30) + timedelta(days=45))
