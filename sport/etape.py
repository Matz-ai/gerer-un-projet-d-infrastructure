"""Une étape du flow Kestra : python -m sport.etape charger|trajets|calculer|controler|surveiller

Chaque étape est suivie dans suivi.etapes. Les logs ne montrent que des nombres : ni nom, ni salaire."""
import argparse
import os
import sys
from datetime import date

from sport.base import connexion
from sport.suivi import resume, suivre

# Un message part en ~1 s : 5 minutes d'attente veut dire que le relais, Redpanda ou Slack est en panne.
ATTENTE_MAX_S = 300


def charger():
    from sport.charger_fichiers import charger_dossier
    with connexion() as conn:  # valide avant d'échouer : la liste des anomalies doit rester en base
        salaries, anomalies, retires = charger_dossier(conn)
    if retires is None:
        bloquantes = sum(a["gravite"] == "bloquante" for a in anomalies)
        raise ValueError(f"fichiers refusés, {bloquantes} anomalie(s) bloquante(s) : voir rh.anomalies_chargement")
    print(f"{len(salaries)} salariés chargés, {retires} retirés, {len(anomalies)} avertissements")
    return len(salaries)


def trajets():
    from sport.trajets import appliquer_cache, client_depuis_env, completer_cache
    with connexion() as conn:
        calculees, inconnues = completer_cache(conn, client_depuis_env())
        appliquer_cache(conn)
    print(f"{calculees} distances calculées, {inconnues} inconnues (trajets « à vérifier »)")
    return calculees


def calculer():
    from sport.recalculer import recalculer
    with connexion() as conn:
        nb = recalculer(conn, date.today())
    print(f"{nb} résultats calculés, historique compris")
    return nb


def controler():
    # Importé ici : Soda est lourd, et les autres étapes n'en ont pas besoin.
    from sport.controler import controler as controler_donnees
    return controler_donnees()


def etat_temps_reel(conn):
    """Renvoie (événements en attente, message d'alerte ou None)."""
    redpanda, slack, age = conn.execute(
        "SELECT attente_redpanda, attente_slack, plus_ancienne_attente_s FROM bi.suivi_temps_reel").fetchone()
    # Depuis la surveillance précédente : un même rejet n'alerte qu'une fois.
    rejets = conn.execute(
        """SELECT count(*) FROM suivi.rejets WHERE recu_le > coalesce(
               (SELECT max(debut) FROM suivi.etapes WHERE etape = 'surveiller' AND etat <> 'en_cours'), '-infinity')"""
    ).fetchone()[0]
    print(f"En attente : {redpanda} vers Redpanda, {slack} vers Slack (la plus ancienne : {age} s). Rejets : {rejets}")
    alerte = f"temps réel à vérifier : {age} s d'attente, {rejets} nouveau(x) rejet(s)"
    return redpanda + slack, alerte if age > ATTENTE_MAX_S or rejets else None


def surveiller():
    with connexion() as conn:
        en_attente, alerte = etat_temps_reel(conn)
    if alerte:
        raise ValueError(alerte)
    return en_attente


ETAPES = {f.__name__: f for f in (charger, trajets, calculer, controler, surveiller)}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("etape", choices=ETAPES)
    etape = parser.parse_args().etape
    try:
        with suivre(etape, os.environ.get("FLUX", "manuel"), os.environ.get("EXECUTION")) as mesure:
            mesure.lignes = ETAPES[etape]()
    except Exception as erreur:
        # Pas de trace Python complète : elle pourrait recopier une donnée RH dans les logs.
        sys.exit(f"ÉCHEC de l'étape {etape} : {resume(erreur)}")
