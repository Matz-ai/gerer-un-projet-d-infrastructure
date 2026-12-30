"""Assemble le zip à déposer : support PDF, lien GitHub et rapport Power BI. Refuse s'il manque quelque chose
ou si le dossier livrables/ contient un fichier de données ou un .env."""
import argparse
import zipfile
from pathlib import Path

RACINE = Path(__file__).parent.parent
SUPPORT = "ZINZEN_Mathieu_Option_B_1_support_122026.pdf"
LIEN = "ZINZEN_Mathieu_Option_B_2_lien_122026.txt"
RAPPORT = "ZINZEN_Mathieu_Option_B_3_rapport_122026.pbix"
SOURCE = "ZINZEN_Mathieu_Option_B_1_support_122026.pptx"  # sert à produire le PDF, reste hors du zip
ZIP = "Gérez_un_projet_d'infrastructure_(Option B) ZINZEN_Mathieu.zip"
DONNEES = {".xlsx", ".xls", ".xlsm", ".csv", ".tsv", ".json", ".parquet", ".sql", ".dump", ".bak", ".db", ".env"}
TAILLE_MAX = 200 * 1024 * 1024  # limite de la consigne
A_COMPLETER = "À COMPLÉTER"


def est_interdit(nom):
    fichier = Path(nom.lower())
    return fichier.name.startswith(".env") or fichier.suffix in DONNEES


def controler(dossier, racine):
    """Renvoie ({nom dans le zip: chemin}, refus, emplacements du support encore vides)."""
    refus, a_completer = [], []
    # Le guide d'ouverture du rapport l'enregistre à la racine du projet : les deux endroits sont acceptés.
    rapport = dossier / RAPPORT if (dossier / RAPPORT).exists() else racine / RAPPORT
    fichiers = {SUPPORT: dossier / SUPPORT, LIEN: dossier / LIEN, RAPPORT: rapport}
    for nom, chemin in fichiers.items():
        if not chemin.exists() or not chemin.stat().st_size:
            refus.append(f"livrable manquant ou vide : {nom}")

    for chemin in dossier.rglob("*"):
        if chemin.is_file() and chemin.name not in (*fichiers, SOURCE):
            raison = "fichier de données ou .env" if est_interdit(chemin.name) else "fichier inattendu"
            refus.append(f"{raison} dans {dossier.name}/ : {chemin.relative_to(dossier)}")

    if fichiers[SUPPORT].exists() and not fichiers[SUPPORT].read_bytes().startswith(b"%PDF"):
        refus.append(f"{SUPPORT} n'est pas un PDF")
    if fichiers[LIEN].exists() and "https://github.com/" not in fichiers[LIEN].read_text(encoding="utf-8"):
        refus.append(f"{LIEN} ne contient pas de lien GitHub")
    if rapport.exists():
        if not zipfile.is_zipfile(rapport):  # un .pbix est une archive zip
            refus.append(f"{RAPPORT} n'est pas un fichier Power BI")
        else:
            with zipfile.ZipFile(rapport) as archive:
                refus += [f"fichier de données dans {RAPPORT} : {n}" for n in archive.namelist()
                          if est_interdit(n) and not n.lower().endswith(".json")]  # .json : réglages du rapport

    source = dossier / SOURCE
    if source.exists():
        # Une minute de marge : git écrit les deux fichiers presque en même temps.
        if fichiers[SUPPORT].exists() and source.stat().st_mtime > fichiers[SUPPORT].stat().st_mtime + 60:
            refus.append("le PowerPoint est plus récent que le PDF : refaire l'export PDF")
        with zipfile.ZipFile(source) as archive:
            a_completer = [n for n in archive.namelist() if n.startswith("ppt/slides/slide")
                           and A_COMPLETER in archive.read(n).decode("utf-8")]
    return fichiers, refus, a_completer


def assembler(dossier, racine, accepter_vides=False):
    """Écrit le zip et renvoie son chemin, ou lève ValueError avec la liste des refus."""
    fichiers, refus, a_completer = controler(dossier, racine)
    if a_completer and not accepter_vides:
        refus.append(f"{len(a_completer)} diapo(s) avec « {A_COMPLETER} » : les compléter, "
                     "ou ajouter --accepter-vides pour livrer quand même")
    if refus:
        raise ValueError("\n".join(f"- {r}" for r in refus))
    sortie = racine / ZIP
    provisoire = sortie.with_suffix(".tmp")
    with zipfile.ZipFile(provisoire, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, chemin in fichiers.items():
            archive.write(chemin, nom)
    if provisoire.stat().st_size > TAILLE_MAX:
        provisoire.unlink()
        raise ValueError("- le zip dépasse 200 Mo")
    provisoire.replace(sortie)  # un zip refusé ne remplace jamais le précédent
    return sortie


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--accepter-vides", action="store_true",
                        help=f"livrer même si le support contient encore « {A_COMPLETER} »")
    args = parser.parse_args()
    try:
        sortie = assembler(RACINE / "livrables", RACINE, args.accepter_vides)
    except ValueError as erreur:
        raise SystemExit(f"ZIP REFUSÉ\n{erreur}")
    with zipfile.ZipFile(sortie) as archive:
        contenu = "\n".join(f"  {i.filename} ({i.file_size / 1024:.0f} Ko)" for i in archive.infolist())
    print(f"ZIP PRÊT : {sortie.name}\n{contenu}")
