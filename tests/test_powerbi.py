"""Le projet Power BI est du texte : on vérifie ici qu'il colle à la base, sans avoir besoin de Power BI Desktop."""
import json
import re
from pathlib import Path

DOSSIER = Path(__file__).parent.parent / "powerbi"
TABLES = sorted((DOSSIER / "Sport.SemanticModel/definition/tables").glob("*.tmdl"))
VISUELS = sorted((DOSSIER / "Sport.Report/definition/pages").glob("*/visuals/*/visual.json"))
TYPES = {"integer": "int64", "bigint": "int64", "numeric": "double", "text": "string", "date": "dateTime",
         "timestamp without time zone": "dateTime"}


def lire_modele():
    """{table: (vue SQL, {colonne: type}, {mesure: formule DAX})}"""
    modele = {}
    for fichier in TABLES:
        texte = fichier.read_text(encoding="utf-8")
        modele[fichier.stem] = (
            re.search(r'Item = "(\w+)"', texte)[1],
            dict(re.findall(r"\tcolumn (\w+)\n\t\tdataType: (\w+)", texte)),
            {nom.strip("'"): dax for nom, dax in re.findall(r"\tmeasure ('[^']+'|\w+) = (.+)", texte)})
    return modele


def champs(noeud):
    """Tous les couples (table, champ) cités dans un visuel."""
    if isinstance(noeud, dict):
        if "Property" in noeud and "Entity" in noeud["Expression"]["SourceRef"]:  # sinon : alias interne d'un filtre
            yield noeud["Expression"]["SourceRef"]["Entity"], noeud["Property"]
        for valeur in noeud.values():
            yield from champs(valeur)
    elif isinstance(noeud, list):
        for valeur in noeud:
            yield from champs(valeur)


def test_colonnes_identiques_a_la_base(conn):
    for vue, colonnes, _ in lire_modele().values():
        en_base = conn.execute("""SELECT column_name, data_type FROM information_schema.columns
                                  WHERE table_schema = 'bi' AND table_name = %s""", (vue,)).fetchall()
        assert colonnes == {nom: TYPES[type_sql] for nom, type_sql in en_base}, vue


def test_chaque_vue_est_dans_le_modele(conn):
    vues = {v for v, in conn.execute("SELECT table_name FROM information_schema.views WHERE table_schema = 'bi'")}
    assert vues == {vue for vue, _, _ in lire_modele().values()}


def test_noms_sans_conflit():
    # Power BI ignore la casse, et refuse une mesure qui porte le nom d'une colonne de sa table ou d'une autre mesure.
    mesures = [nom.lower() for _, _, ms in lire_modele().values() for nom in ms]
    assert len(mesures) == len(set(mesures))
    for table, (_, colonnes, ms) in lire_modele().items():
        assert not {c.lower() for c in colonnes} & {m.lower() for m in ms}, table


def test_dax_ne_cite_que_des_champs_existants():
    modele = lire_modele()
    toutes = {nom for _, _, ms in modele.values() for nom in ms}
    for _, _, mesures in modele.values():
        for dax in mesures.values():
            for table, champ in re.findall(r"(\w*)\[([^\]]+)\]", dax):
                assert champ in (modele[table][1] if table else toutes), dax


def test_visuels_ne_citent_que_des_champs_existants():
    modele = lire_modele()
    assert VISUELS
    for fichier in VISUELS:
        for table, champ in champs(json.loads(fichier.read_text(encoding="utf-8"))):
            assert champ in modele[table][1] or champ in modele[table][2], f"{fichier} : {table}[{champ}]"


def test_quatre_pages_au_plus():
    pages = json.loads((DOSSIER / "Sport.Report/definition/pages/pages.json").read_text(encoding="utf-8"))
    assert 0 < len(pages["pageOrder"]) <= 4


def test_tout_en_directquery_et_sans_secret():
    assert all("mode: directQuery" in f.read_text(encoding="utf-8") for f in TABLES)
    for fichier in DOSSIER.rglob("*"):
        if fichier.suffix in {".tmdl", ".json", ".pbip", ".pbir", ".pbism"}:
            assert not re.search(r"password|mot_de_passe|user ?id|uid=", fichier.read_text(encoding="utf-8"), re.I), fichier


def test_guide_de_secours_a_jour():
    guide = (DOSSIER / "refaire_a_la_main.md").read_text(encoding="utf-8")
    for table, (vue, _, mesures) in lire_modele().items():
        assert f"| `bi.{vue}` | `{table}` |" in guide
        for nom, dax in mesures.items():
            assert f"{nom} = {dax}\n" in guide, nom
