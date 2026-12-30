"""Démo de soutenance : python -m sport.demo preparer|course|remettre

preparer : démarre tout, remet les données au point de départ et vérifie que chaque pièce répond.
course   : enregistre une course et attend que son message soit parti.
remettre : taux de prime à 5 % et recalcul."""
import argparse
import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

from sport import etape
from sport.base import connexion
from sport.charger_fichiers import charger_dossier
from sport.messages import lire_evenement, rediger
from sport.nouvelle_activite import saisir
from sport.recalculer import afficher, changer_taux, recalculer, tout_recalculer
from sport.simuler import enregistrer, simuler

RACINE = Path(__file__).parent.parent
TAUX = 5
# Sert à retrouver les courses des répétitions, et seulement elles, pour les retirer.
COMMENTAIRE = "Démo de soutenance"
# Chiffres du support. Ils ne dépendent pas du jour : même graine et même durée donnent les mêmes activités.
SUPPORT = {"Salariés": 161, "Prime si tout est validé (€)": Decimal("172482.50"), "Jours bien-être": 475,
           "Activités sur 12 mois": 8786, "Saisies en direct": 0}


def verifier_env():
    def lire(nom):
        lignes = (RACINE / nom).read_text(encoding="utf-8").splitlines()
        return dict(ligne.split("=", 1) for ligne in lignes if "=" in ligne and not ligne.startswith("#"))
    if not (RACINE / ".env").exists():
        raise ValueError("fichier .env absent : voir « Installation » dans README.md")
    env = lire(".env")
    # Vide dans l'exemple (Slack, Google, dossier des fichiers) = facultatif : son absence ne bloque pas la démo.
    a_remplir = [cle for cle, exemple in lire(".env.example").items()
                 if exemple.strip() and env.get(cle, "").strip() in ("", "a_remplacer")]
    if a_remplir:
        raise ValueError(f"variables à remplir dans .env : {', '.join(a_remplir)}")
    return "toutes les variables sont remplies"


def demarrer():
    # --wait : rend la main quand la base, Redpanda et Kestra répondent, pas seulement quand ils sont lancés.
    resultat = subprocess.run(["docker", "compose", "up", "-d", "--wait"], cwd=RACINE, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    if resultat.returncode:
        raise RuntimeError((resultat.stderr.strip().splitlines() or ["Docker ne répond pas"])[-1])
    return "base, Redpanda, relais, notifieur et Kestra démarrés"


def remettre_les_donnees():
    with connexion("admin") as conn:
        if conn.execute("SELECT to_regclass('bi.cout_primes')").fetchone()[0] is None:
            raise ValueError("base trop ancienne : voir « Mettre à jour une base existante » dans README.md")
        repetitions = conn.execute("DELETE FROM sport.activites WHERE source = 'reel' AND commentaire = %s",
                                   (COMMENTAIRE,)).rowcount
        salaries, anomalies, retires = charger_dossier(conn)
    if retires is None:
        raise ValueError("fichiers refusés : voir rh.anomalies_chargement")
    etape.trajets()
    with connexion("admin") as conn:
        a_simuler = conn.execute("SELECT id_salarie, sport_declare FROM rh.salaries ORDER BY id_salarie").fetchall()
        enregistrer(conn, simuler(a_simuler, date.today()))
        changer_taux(conn, TAUX)
        recalculer(conn, date.today())
    return (f"{len(salaries)} salariés, {len(anomalies)} avertissements, taux à {TAUX} %, "
            f"{repetitions} course(s) de répétition retirée(s)")


def verifier_temps_reel():
    time.sleep(2)  # laisse partir un éventuel message en retard
    with connexion() as conn:
        en_attente, _ = etape.etat_temps_reel(conn)
    if en_attente:
        raise ValueError(f"{en_attente} message(s) bloqué(s) : docker compose logs notifieur")
    return "aucun message en attente"


def verifier_kestra():
    acces = f"{os.environ['KESTRA_UTILISATEUR']}:{os.environ['KESTRA_MOT_DE_PASSE']}"
    adresse = f"http://127.0.0.1:{os.environ.get('KESTRA_PORT', '8085')}"
    for flux in ("pipeline", "surveillance"):
        requete = urllib.request.Request(f"{adresse}/api/v1/main/flows/sport/{flux}",
                                         headers={"Authorization": "Basic " + base64.b64encode(acces.encode()).decode()})
        urllib.request.urlopen(requete, timeout=10).close()  # flow absent ou mot de passe faux : exception
    return f"les 2 flows sont chargés, interface sur {adresse}"


def chiffres_du_rapport():
    """Les chiffres que Power BI affiche, lus avec son propre rôle."""
    with connexion("powerbi") as conn:
        return dict(zip(SUPPORT, conn.execute(
            """SELECT (SELECT count(*) FROM bi.jours_bien_etre), (SELECT sum(montant) FROM bi.cout_primes),
                      (SELECT sum(jours_bien_etre) FROM bi.jours_bien_etre), (SELECT count(*) FROM bi.pratique_sportive),
                      (SELECT count(*) FROM bi.pratique_sportive WHERE origine = 'Saisie en direct')""").fetchone()))


def preparer():
    print("Préparation de la démo (quelques minutes la première fois)\n", flush=True)
    for titre, verification in (
        ("Réglages", verifier_env), ("Services", demarrer), ("Données", remettre_les_donnees),
        ("Contrôles Soda", lambda: f"{etape.controler()} contrôles OK"), ("Temps réel", verifier_temps_reel),
        ("Kestra", verifier_kestra),
        ("Accès du rapport", lambda: f"{chiffres_du_rapport()['Salariés']} salariés lus avec le rôle powerbi"),
    ):
        details = io.StringIO()  # montrés seulement en cas d'échec : l'écran reste lisible
        try:
            with contextlib.redirect_stdout(details):
                bilan = verification()
            print(f"[OK] {titre} : {bilan}", flush=True)
        except (Exception, SystemExit) as erreur:
            print(details.getvalue(), end="")
            # Première ligne seulement : la suite d'une erreur SQL peut citer une donnée RH.
            print(f"[KO] {titre} : {(str(erreur).splitlines() or [type(erreur).__name__])[0]}\n\nPAS PRÊT")
            return False
    print(f"\n{'Chiffre':<32}{'Rapport':>12}{'Support':>12}")
    chiffres = chiffres_du_rapport()
    for nom, valeur in chiffres.items():
        print(f"{nom:<32}{valeur!s:>12}{SUPPORT[nom]!s:>12}{'' if valeur == SUPPORT[nom] else '   <- différent'}")
    print("\nSlack :", "vrai canal" if os.environ.get("SLACK_WEBHOOK_URL", "").strip()
          else "mode à blanc, le message s'affiche dans le terminal")
    print("PRÊT" if chiffres == SUPPORT else "PRÊT, mais les chiffres ne sont pas ceux du support")
    return True


def course(id_salarie, km, minutes, attente_max=30):
    with connexion() as conn:
        if id_salarie is None:
            id_salarie, = conn.execute(
                "SELECT min(id_salarie) FROM rh.salaries WHERE sport_declare = 'Course à pied'").fetchone()
        id_activite, avant, apres = saisir(conn, id_salarie, "Course à pied", km, minutes, COMMENTAIRE)
    print(f"{datetime.now():%H:%M:%S}  Course {id_activite} enregistrée pour le salarié {id_salarie} : "
          f"{avant[0]} -> {apres[0]} activités sur 12 mois", flush=True)
    with connexion("temps_reel") as conn:
        conn.autocommit = True
        limite = time.monotonic() + attente_max
        while time.monotonic() < limite:
            contenu, delai = conn.execute(
                """SELECT contenu, extract(epoch FROM envoye_le - cree_le) FROM sport.evenements
                   WHERE id_activite = %s""", (id_activite,)).fetchone()
            if delai is not None:
                mode = "Slack" if os.environ.get("SLACK_WEBHOOK_URL", "").strip() else "Slack, mode à blanc"
                print(f"{datetime.now():%H:%M:%S}  {mode}, {delai:.1f} s après la saisie :\n\n"
                      f"  {rediger(lire_evenement(json.dumps(contenu)))}\n\nDans Power BI : bouton Actualiser.")
                return True
            time.sleep(0.2)
    print(f"Aucun message après {attente_max} s : docker compose logs notifieur")
    return False


def remettre():
    resultat = tout_recalculer(TAUX)
    if resultat is None:
        print("Fichiers refusés, le taux n'a pas changé : voir rh.anomalies_chargement.")
        return False
    afficher(f"TAUX REMIS À {TAUX} %", resultat[1])
    return True


if __name__ == "__main__":
    # Emoji et accents : un terminal ancien affiche « ? » au lieu d'arrêter la démo.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("preparer", "course", "remettre"))
    parser.add_argument("--salarie", type=int, help="course : identifiant du salarié (un coureur déclaré par défaut)")
    parser.add_argument("--km", type=float, default=10.8)
    parser.add_argument("--minutes", type=int, default=46)
    args = parser.parse_args()
    try:
        if args.action == "course":
            reussi = course(args.salarie, args.km, args.minutes)
        else:
            reussi = preparer() if args.action == "preparer" else remettre()
    except psycopg.OperationalError:
        sys.exit("La base ne répond pas : lancer d'abord python -m sport.demo preparer")
    sys.exit(0 if reussi else 1)
