"""Recalcule tout l'historique : recharge les fichiers, change le taux si demandé, affiche l'avant et l'après."""
import argparse
from datetime import date

from sport.base import connexion
from sport.calculer import calculer
from sport.charger_fichiers import charger_dossier


def recalculer(conn, aujourd_hui):
    """Recalcule chaque date déjà connue, et celle du jour. Renvoie le nombre de résultats écrits."""
    dates = {d for d, in conn.execute("SELECT DISTINCT date_reference FROM rh.eligibilite")} | {aujourd_hui}
    return sum(calculer(conn, d) for d in sorted(dates))


def changer_taux(conn, pourcentage):
    if not 0 <= pourcentage <= 100:
        raise ValueError(f"taux hors de 0 à 100 % : {pourcentage}")
    conn.execute("UPDATE rh.parametres SET valeur = trim_scale(%s::numeric / 100) WHERE cle = 'taux_prime'",
                 (str(pourcentage),))


def indicateurs(conn):
    """{date: (taux, prime versée, prime en attente, jours bien-être)}"""
    return {ligne[0]: ligne[1:] for ligne in conn.execute(
        """SELECT date_reference, taux_applique, cout_primes, cout_en_attente, jours_bien_etre
           FROM rh.historique_indicateurs""")}


def afficher(titre, resultats):
    print(f"{titre}\n  {'date':<12}{'taux':>7}{'prime versée':>16}{'prime en attente':>18}{'jours':>7}")
    for jour, (taux, versee, attente, jours) in sorted(resultats.items()):
        print(f"  {jour!s:<12}{taux * 100:>6.1f}%{versee:>16,.2f}{attente:>18,.2f}{jours:>7}")


def tout_recalculer(taux=None):
    """Renvoie (avant, après, nombre de résultats), ou None si les fichiers sont refusés."""
    # Changer une règle métier demande le rôle admin ; sinon le rôle limité du pipeline suffit.
    # Une seule transaction : fichiers, taux et résultats changent ensemble, ou rien ne change.
    with connexion("pipeline" if taux is None else "admin") as conn:
        avant = indicateurs(conn)
        _, _, retires = charger_dossier(conn)
        if retires is None:
            return None
        if taux is not None:
            changer_taux(conn, taux)
        nb = recalculer(conn, date.today())
        return avant, indicateurs(conn), nb


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--taux", type=float, help="nouveau taux de prime en %% (7 = 7 %%)")
    resultat = tout_recalculer(parser.parse_args().taux)
    if resultat is None:
        raise SystemExit("Fichiers refusés, rien n'a changé : voir rh.anomalies_chargement.")
    avant, apres, nb = resultat
    afficher("AVANT", avant)
    afficher("APRÈS", apres)
    print(f"{nb} résultats recalculés sur {len(apres)} date(s).")
