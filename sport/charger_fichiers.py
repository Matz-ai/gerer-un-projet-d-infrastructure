"""Charge les vrais fichiers RH et sportifs, après contrôles. Une anomalie bloquante arrête le chargement."""
import argparse
import os
import re
from datetime import date, datetime
from pathlib import Path

import openpyxl

from sport.base import connexion
from sport.simuler import SPORTS
from sport.trajets import appliquer_cache

FICHIER_RH = "donnees_rh.xlsx"
FICHIER_SPORT = "donnees_sportives.xlsx"

# Libellés du fichier RH -> valeurs de la base. Un libellé absent de cette liste est une anomalie bloquante :
# on ne devine pas si un nouveau mode de déplacement donne droit à la prime.
MODES = {
    "Marche/running": "marche",
    "Vélo/Trottinette/Autres": "velo",
    "Transports en commun": "transports",
    "véhicule thermique/électrique": "voiture",
}
# Fautes de frappe connues, corrigées mais signalées à chaque chargement.
CORRECTIONS_SPORT = {"Runing": "Course à pied"}
# Hors de cette plage, le salaire est chargé mais signalé (erreur de saisie probable : mensuel, centimes...).
SALAIRE_PLAUSIBLE = (15_000, 200_000)


def dossier():
    """Dossier des fichiers reçus, réglable dans .env : les vrais fichiers ne sont jamais dans le dépôt."""
    return Path(os.environ.get("DOSSIER_DONNEES") or Path(__file__).parent.parent / "data" / "raw")


def lire_excel(chemin):
    """Renvoie [(numéro de ligne Excel, {en-tête: valeur})], sans les lignes entièrement vides."""
    feuille = openpyxl.load_workbook(chemin, read_only=True).active
    lignes = feuille.iter_rows(values_only=True)
    entetes = [str(e).strip() if e is not None else None for e in next(lignes)]
    # Excel garde parfois des centaines de lignes vides mises en forme : ce ne sont pas des données.
    return [(numero, dict(zip(entetes, valeurs)))
            for numero, valeurs in enumerate(lignes, start=2)
            if any(v not in (None, "") for v in valeurs)]


def entier(valeur):
    """Excel renvoie 59019.0 : on accepte un nombre entier, rien d'autre."""
    if isinstance(valeur, (int, float)) and float(valeur).is_integer():
        return int(valeur)
    if isinstance(valeur, str) and valeur.strip().isdigit():
        return int(valeur)
    return None


def texte(valeur):
    return str(valeur).strip() if valeur not in (None, "") and str(valeur).strip() else None


def controler(lignes_rh, lignes_sport, aujourd_hui=None):
    """Renvoie (salariés à charger, anomalies). Aucune valeur n'est modifiée sans être signalée."""
    aujourd_hui = aujourd_hui or date.today()
    anomalies = []

    def signaler(fichier, ligne, id_salarie, gravite, message):
        anomalies.append({"fichier": fichier, "ligne": ligne, "id_salarie": id_salarie,
                          "gravite": gravite, "message": message})

    salaries = {}
    for ligne, l in lignes_rh:
        id_salarie = entier(l.get("ID salarié"))
        if id_salarie is None:
            signaler(FICHIER_RH, ligne, None, "bloquante", f"identifiant absent ou non entier : {l.get('ID salarié')!r}")
            continue
        if id_salarie in salaries:
            signaler(FICHIER_RH, ligne, id_salarie, "bloquante", "identifiant en double")
            continue
        for colonne in ("Nom", "Prénom", "BU"):
            if not texte(l.get(colonne)):
                signaler(FICHIER_RH, ligne, id_salarie, "bloquante", f"{colonne} absent")

        salaire = l.get("Salaire brut")
        if not isinstance(salaire, (int, float)) or salaire <= 0:
            signaler(FICHIER_RH, ligne, id_salarie, "bloquante", f"salaire absent ou non positif : {salaire!r}")
        elif not SALAIRE_PLAUSIBLE[0] <= salaire <= SALAIRE_PLAUSIBLE[1]:
            signaler(FICHIER_RH, ligne, id_salarie, "avertissement", f"salaire inhabituel : {salaire}")

        mode = MODES.get(texte(l.get("Moyen de déplacement")))
        if mode is None:
            signaler(FICHIER_RH, ligne, id_salarie, "bloquante",
                     f"mode de déplacement inconnu : {l.get('Moyen de déplacement')!r}")

        # Les dates ne sont pas gardées, mais une date absurde trahit souvent une ligne décalée ou mal saisie.
        naissance, embauche = l.get("Date de naissance"), l.get("Date d'embauche")
        if not isinstance(naissance, datetime) or not isinstance(embauche, datetime):
            signaler(FICHIER_RH, ligne, id_salarie, "avertissement", "date de naissance ou d'embauche illisible")
        elif embauche.date() > aujourd_hui:
            signaler(FICHIER_RH, ligne, id_salarie, "avertissement", "date d'embauche dans le futur")
        elif (embauche - naissance).days < 16 * 365:
            signaler(FICHIER_RH, ligne, id_salarie, "avertissement", "embauché avant 16 ans")

        adresse = texte(l.get("Adresse du domicile"))
        # « …, 34000 Ville » : sans code postal, Google Maps risque de choisir une autre ville du même nom.
        if not adresse or not re.search(r", \d{5} \S", adresse):
            signaler(FICHIER_RH, ligne, id_salarie, "avertissement",
                     "adresse absente ou sans « , code postal ville » : distance à vérifier")

        salaries[id_salarie] = {
            "id_salarie": id_salarie, "nom": texte(l.get("Nom")), "prenom": texte(l.get("Prénom")),
            "departement": texte(l.get("BU")), "salaire_brut_annuel": salaire,
            "moyen_deplacement": mode, "adresse": adresse, "sport_declare": None,
        }

    vus = set()
    for ligne, l in lignes_sport:
        id_salarie = entier(l.get("ID salarié"))
        if id_salarie is None:
            signaler(FICHIER_SPORT, ligne, None, "bloquante", f"identifiant absent ou non entier : {l.get('ID salarié')!r}")
            continue
        if id_salarie in vus:
            signaler(FICHIER_SPORT, ligne, id_salarie, "bloquante", "identifiant en double")
            continue
        vus.add(id_salarie)
        if id_salarie not in salaries:
            signaler(FICHIER_SPORT, ligne, id_salarie, "bloquante", "absent du fichier RH")
            continue
        sport = texte(l.get("Pratique d'un sport"))
        if sport in CORRECTIONS_SPORT:
            signaler(FICHIER_SPORT, ligne, id_salarie, "avertissement",
                     f"« {sport} » lu comme « {CORRECTIONS_SPORT[sport]} »")
            sport = CORRECTIONS_SPORT[sport]
        elif sport and sport not in SPORTS:
            signaler(FICHIER_SPORT, ligne, id_salarie, "avertissement", f"sport inconnu du simulateur : {sport}")
        salaries[id_salarie]["sport_declare"] = sport  # vide = pas de sport déclaré, ce n'est pas une erreur

    for id_salarie in sorted(salaries.keys() - vus):
        signaler(FICHIER_SPORT, None, id_salarie, "bloquante", "absent du fichier sportif")
    return list(salaries.values()), anomalies


def charger(conn, salaries, anomalies):
    """Enregistre les anomalies ; charge les salariés seulement s'il n'y a rien de bloquant.
    Renvoie le nombre de salariés retirés, ou None si le chargement est refusé."""
    conn.execute("DELETE FROM rh.anomalies_chargement")
    conn.cursor().executemany(
        """INSERT INTO rh.anomalies_chargement (fichier, ligne, id_salarie, gravite, message)
           VALUES (%(fichier)s, %(ligne)s, %(id_salarie)s, %(gravite)s, %(message)s)""",
        anomalies,
    )
    if any(a["gravite"] == "bloquante" for a in anomalies):
        return None  # la base garde le dernier chargement correct

    # ON CONFLICT : relancer met à jour au lieu de dupliquer. La distance n'est pas écrasée ici,
    # elle vient du cache Google Maps juste après.
    conn.cursor().executemany(
        """
        INSERT INTO rh.salaries (id_salarie, nom, prenom, departement, salaire_brut_annuel,
                                 moyen_deplacement, adresse, sport_declare, source)
        VALUES (%(id_salarie)s, %(nom)s, %(prenom)s, %(departement)s, %(salaire_brut_annuel)s,
                %(moyen_deplacement)s, %(adresse)s, %(sport_declare)s, 'officiel')
        ON CONFLICT (id_salarie) DO UPDATE SET
            nom = EXCLUDED.nom, prenom = EXCLUDED.prenom, departement = EXCLUDED.departement,
            salaire_brut_annuel = EXCLUDED.salaire_brut_annuel, moyen_deplacement = EXCLUDED.moyen_deplacement,
            adresse = EXCLUDED.adresse, sport_declare = EXCLUDED.sport_declare, source = EXCLUDED.source
        """,
        salaries,
    )
    # Le fichier fait foi : le jeu fictif et les salariés partis sont retirés, avec leurs activités et résultats,
    # sinon le calcul mélangerait vrais et faux salariés.
    ids = [s["id_salarie"] for s in salaries]
    conn.execute("DELETE FROM rh.eligibilite WHERE id_salarie <> ALL(%s)", (ids,))
    conn.execute("DELETE FROM sport.activites WHERE id_salarie <> ALL(%s)", (ids,))
    retires = conn.execute("DELETE FROM rh.salaries WHERE id_salarie <> ALL(%s)", (ids,)).rowcount
    appliquer_cache(conn)
    return retires


def departs_a_confirmer(conn, salaries):
    """Retirer un salarié efface ses activités. Une activité saisie en direct n'existe nulle part ailleurs :
    un fichier tronqué ne doit pas la faire disparaître sans qu'une personne ait confirmé le départ."""
    lignes = conn.execute(
        """SELECT s.id_salarie, count(*) FROM sport.activites a JOIN rh.salaries s USING (id_salarie)
           WHERE a.source = 'reel' AND s.source = 'officiel' AND s.id_salarie <> ALL(%s)
           GROUP BY s.id_salarie ORDER BY s.id_salarie""",
        ([s["id_salarie"] for s in salaries],),
    ).fetchall()
    return [{"fichier": FICHIER_RH, "ligne": None, "id_salarie": id_salarie, "gravite": "bloquante",
             "message": f"absent du fichier mais {nb} activité(s) saisie(s) en direct : confirmer avec --retirer-partis"}
            for id_salarie, nb in lignes]


def charger_dossier(conn, retirer_partis=False):
    """Lit, contrôle et charge les fichiers reçus. Renvoie (salariés, anomalies, retirés ou None si refusé)."""
    salaries, anomalies = controler(lire_excel(dossier() / FICHIER_RH), lire_excel(dossier() / FICHIER_SPORT))
    if not retirer_partis:
        anomalies += departs_a_confirmer(conn, salaries)
    return salaries, anomalies, charger(conn, salaries, anomalies)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retirer-partis", action="store_true",
                        help="confirme le départ des salariés absents du fichier : leurs activités sont effacées")
    args = parser.parse_args()
    with connexion() as conn:  # valide à la sortie, y compris la liste des anomalies d'un chargement refusé
        salaries, anomalies, retires = charger_dossier(conn, args.retirer_partis)
    for a in anomalies:
        print(f"[{a['gravite']}] {a['fichier']} ligne {a['ligne']}, salarié {a['id_salarie']} : {a['message']}")
    if retires is None:
        raise SystemExit("Chargement refusé : anomalies bloquantes ci-dessus, la base n'a pas changé.")
    print(f"{len(salaries)} salariés chargés, {retires} retirés, {len(anomalies)} avertissements "
          "(liste : rh.anomalies_chargement)")
