"""Notifieur : lit les événements dans Redpanda et publie un message Slack par nouvelle activité."""
import json
import logging
import os
import time
import urllib.request
from datetime import datetime

from confluent_kafka import Consumer, Producer, TopicPartition

from sport.base import connexion
from sport.messages import lire_evenement, rediger
from sport.redpanda import SERVEUR, TOPIC, TOPIC_REJETS, creer_topics
from sport.suivi import resume

log = logging.getLogger("notifieur")


def envoyer_slack(texte, url):
    """Lève une exception si Slack ne répond pas 2xx : le message sera réessayé."""
    if not url:
        log.info("[à blanc] %s", texte)  # pas de webhook : on montre le message sans rien envoyer
        return
    requete = urllib.request.Request(url, data=json.dumps({"text": texte}).encode(),
                                     headers={"Content-Type": "application/json"})
    urllib.request.urlopen(requete, timeout=10).close()  # erreur HTTP ou réseau : exception


def traiter(brut, conn, producteur, url):
    """Renvoie « envoyé », « doublon » ou « rejeté ». Une panne Slack ou base remonte en exception."""
    try:
        evenement = lire_evenement(brut)
        ligne = conn.execute("SELECT envoye_le FROM sport.evenements WHERE id_activite = %s",
                             (evenement["id_activite"],)).fetchone()
        if ligne is None:
            raise ValueError("événement inconnu de la base")  # seule la base peut annoncer une activité
    except ValueError as erreur:
        # Message illisible : mis de côté avec sa raison, il ne bloque pas les suivants.
        producteur.produce(TOPIC_REJETS, value=brut, headers={"erreur": str(erreur)})
        if producteur.flush(10):
            raise RuntimeError("Redpanda n'a pas confirmé la mise de côté")
        # Compté en base pour la surveillance, avec la raison seulement : le contenu peut citer un nom.
        conn.execute("INSERT INTO suivi.rejets (raison) VALUES (%s)", (resume(erreur),))
        log.warning("Message mis de côté (%s)", erreur)
        return "rejeté"
    if ligne[0] is not None:
        log.info("Activité %s déjà annoncée : doublon ignoré", evenement["id_activite"])
        return "doublon"  # déjà sur Slack : le relais l'a republié après un arrêt
    envoyer_slack(rediger(evenement), url)
    conn.execute("UPDATE sport.evenements SET envoye_le = now() WHERE id_activite = %s", (evenement["id_activite"],))
    delai = time.time() - datetime.fromisoformat(evenement["cree_le"]).timestamp() if "cree_le" in evenement else None
    log.info("Activité %s annoncée, %.1f s après l'insertion", evenement["id_activite"], delai or 0)
    return "envoyé"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    url = os.environ.get("SLACK_WEBHOOK_URL", "").strip()
    log.info("Notifieur démarré, %s", "envoi vers Slack" if url else "mode à blanc (SLACK_WEBHOOK_URL vide)")
    creer_topics()
    producteur = Producer({"bootstrap.servers": SERVEUR, "enable.idempotence": True})
    # Validation manuelle : la position n'avance qu'une fois le message traité. Arrêt = reprise au même endroit.
    consommateur = Consumer({"bootstrap.servers": SERVEUR, "group.id": "notifieur-slack",
                             "enable.auto.commit": False, "auto.offset.reset": "earliest",
                             # Après un arrêt brutal, Redpanda rend la main au nouveau notifieur en 10 s et non 45.
                             "session.timeout.ms": 10000})
    consommateur.subscribe([TOPIC])
    conn, attente = None, 1
    try:
        while True:
            message = consommateur.poll(1)
            if message is None or message.error():
                continue
            try:
                if conn is None or conn.broken:
                    conn = connexion("temps_reel")
                    conn.autocommit = True
                traiter(message.value(), conn, producteur, url)
            except Exception as erreur:
                # Slack ou base en panne : on rembobine sur ce message et on réessaie de plus en plus tard.
                log.warning("Envoi impossible (%s), nouvel essai dans %s s", erreur, attente)
                consommateur.seek(TopicPartition(message.topic(), message.partition(), message.offset()))
                time.sleep(attente)
                attente = min(attente * 2, 60)
                continue
            attente = 1
            consommateur.commit(message, asynchronous=False)
    finally:
        consommateur.close()


if __name__ == "__main__":
    main()
