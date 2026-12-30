"""Alerte Slack quand un flow Kestra échoue. Sans SLACK_WEBHOOK_URL, elle est écrite dans les logs."""
import logging
import os
import sys

from sport.notifier import envoyer_slack


def rediger_alerte(flux, tache, execution, lien):
    """Le détail de l'erreur reste dans Kestra : un canal Slack est lu par beaucoup de monde."""
    return (f":rotating_light: Échec du flow « {flux} », étape « {tache} » (exécution {execution}).\n"
            f"Détail et relance : {lien}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)  # stderr = erreur pour Kestra
    texte = rediger_alerte(*(os.environ.get(cle, "?") for cle in ("FLUX", "TACHE", "EXECUTION", "LIEN")))
    envoyer_slack(texte, os.environ.get("SLACK_WEBHOOK_URL", "").strip())
