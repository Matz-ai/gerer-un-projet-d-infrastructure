"""Réglages Redpanda partagés par le relais et le notifieur."""
import os

from confluent_kafka import KafkaError, KafkaException
from confluent_kafka.admin import AdminClient, NewTopic
from dotenv import load_dotenv

load_dotenv()

# REDPANDA_SERVEUR : donné par docker-compose.yml, car « 127.0.0.1 » désigne le conteneur lui-même.
SERVEUR = os.environ.get("REDPANDA_SERVEUR") or f"127.0.0.1:{os.environ.get('REDPANDA_PORT', '19092')}"
TOPIC = "activites"
TOPIC_REJETS = "activites.rejets"  # messages illisibles, mis de côté pour analyse


def creer_topics():
    # Une seule partition : les messages sortent dans l'ordre des activités.
    admin = AdminClient({"bootstrap.servers": SERVEUR})
    nouveaux = [NewTopic(topic, num_partitions=1, replication_factor=1) for topic in (TOPIC, TOPIC_REJETS)]
    for futur in admin.create_topics(nouveaux).values():
        try:
            futur.result()
        except KafkaException as erreur:
            if erreur.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise
