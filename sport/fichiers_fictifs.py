"""Écrit deux fichiers Excel FICTIFS, au format des fichiers reçus : essayer le projet sans aucune donnée réelle."""
import argparse
from datetime import datetime
from pathlib import Path

import openpyxl

from sport.charger_fichiers import FICHIER_RH, FICHIER_SPORT, MODES
from sport.charger_salaries import lire

DOSSIER = Path(__file__).parent.parent / "data" / "fictif" / "fichiers"
COLONNES_RH = ["ID salarié", "Nom", "Prénom", "Date de naissance", "BU", "Date d'embauche", "Salaire brut",
               "Type de contrat", "Nombre de jours de CP", "Adresse du domicile", "Moyen de déplacement"]


def lignes():
    """Renvoie (lignes RH, lignes sport). Les 60 salariés fictifs sont doublés : Soda en attend au moins 100."""
    libelles = {valeur: libelle for libelle, valeur in MODES.items()}
    rh, sport = [], []
    for copie in range(2):
        for rang, s in enumerate(lire(), start=1):
            id_salarie, numero = int(s["id_salarie"]) + 100 * copie, rang + 60 * copie
            rh.append([id_salarie, f"FICTIF-{numero:02d}", s["prenom"], datetime(1985, 1, 1), s["departement"],
                       datetime(2020, 1, 6), float(s["salaire_brut_annuel"]), "CDI", 25,
                       f"{numero} rue Fictive, 00000 Ville-Fictive", libelles[s["moyen_deplacement"]]])
            sport.append([id_salarie, s["sport_declare"]])
    return rh, sport


def ecrire(dossier):
    rh, sport = lignes()
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, entetes, contenu in ((FICHIER_RH, COLONNES_RH, rh),
                                  (FICHIER_SPORT, ["ID salarié", "Pratique d'un sport"], sport)):
        classeur = openpyxl.Workbook()
        for ligne in [entetes, *contenu]:
            classeur.active.append(ligne)
        classeur.save(dossier / nom)
    return len(rh)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dossier", type=Path, default=DOSSIER)
    dossier = parser.parse_args().dossier
    # Mêmes noms que les fichiers reçus : ne jamais écraser les vrais.
    if dossier.resolve() != DOSSIER.resolve() and any((dossier / f).exists() for f in (FICHIER_RH, FICHIER_SPORT)):
        raise SystemExit(f"{dossier} contient déjà des fichiers : rien n'est écrit.")
    print(f"{ecrire(dossier)} salariés fictifs écrits dans {dossier}")
