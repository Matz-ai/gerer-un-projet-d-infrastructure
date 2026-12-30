"""Zip final, fichiers fictifs et point de départ de la démo."""
import zipfile
from collections import Counter
from datetime import date, timedelta

import pytest

from sport.charger_fichiers import controler, lire_excel
from sport.fichiers_fictifs import ecrire
from sport.livrer import LIEN, RAPPORT, SOURCE, SUPPORT, ZIP, assembler
from sport.simuler import simuler, un_an_avant


@pytest.fixture
def dossier(tmp_path):
    """Un dossier livrables/ complet, avec de faux contenus."""
    livrables = tmp_path / "livrables"
    livrables.mkdir()
    (livrables / LIEN).write_text("https://github.com/exemple/projet", encoding="utf-8")
    with zipfile.ZipFile(livrables / SOURCE, "w") as pptx:
        pptx.writestr("ppt/slides/slide1.xml", "<a:t>Bonjour</a:t>")
    (livrables / SUPPORT).write_bytes(b"%PDF-1.7 faux")
    with zipfile.ZipFile(tmp_path / RAPPORT, "w") as pbix:
        pbix.writestr("Report/definition/report.json", "{}")
    return livrables


def test_zip_complet(dossier, tmp_path):
    sortie = assembler(dossier, tmp_path)
    assert sortie.name == ZIP
    assert zipfile.ZipFile(sortie).namelist() == [SUPPORT, LIEN, RAPPORT]  # ni le PowerPoint, ni rien d'autre


@pytest.mark.parametrize("nom", [SUPPORT, LIEN, RAPPORT])
def test_livrable_manquant_refuse(dossier, tmp_path, nom):
    (tmp_path / nom if nom == RAPPORT else dossier / nom).unlink()
    with pytest.raises(ValueError, match="manquant"):
        assembler(dossier, tmp_path)
    assert not (tmp_path / ZIP).exists()


@pytest.mark.parametrize("nom", [".env", ".env.local", "donnees_rh.xlsx", "sous/dossier/salaries.csv"])
def test_donnees_ou_env_refuses(dossier, tmp_path, nom):
    (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
    (dossier / nom).write_text("x")
    with pytest.raises(ValueError, match="données ou .env"):
        assembler(dossier, tmp_path)


def test_donnees_cachees_dans_le_rapport_refusees(dossier, tmp_path):
    with zipfile.ZipFile(tmp_path / RAPPORT, "a") as pbix:
        pbix.writestr("donnees_rh.xlsx", "x")
    with pytest.raises(ValueError, match="dans ZINZEN"):
        assembler(dossier, tmp_path)


def test_support_a_completer_refuse_sauf_accord(dossier, tmp_path):
    with zipfile.ZipFile(dossier / SOURCE, "a") as pptx:
        pptx.writestr("ppt/slides/slide2.xml", "<a:t>À COMPLÉTER : capture</a:t>")
    with pytest.raises(ValueError, match="1 diapo"):
        assembler(dossier, tmp_path)
    assert assembler(dossier, tmp_path, accepter_vides=True).exists()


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
