"""Relais : pousse dans Redpanda les événements écrits par la base (table sport.evenements)."""
import json
import logging
import time

from confluent_kafka import Producer

from sport.base import connexion
from sport.redpanda import SERVEUR, TOPIC, creer_topics

log = logging.getLogger("relais")


def relayer(conn, producteur, lot=100):
    """Publie les événements en attente et renvoie leur nombre."""
    erreurs = []
    with conn.transaction():
        # SKIP LOCKED : un second relais lancé par erreur ne publierait pas les mêmes lignes.
        lignes = conn.execute(
            """SELECT id_activite, contenu FROM sport.evenements WHERE publie_le IS NULL
               ORDER BY id_activite LIMIT %s FOR UPDATE SKIP LOCKED""",
            (lot,),
        ).fetchall()
        for id_activite, contenu in lignes:
            producteur.produce(TOPIC, key=str(id_activite), value=json.dumps(contenu),
                               on_delivery=lambda err, _: err and erreurs.append(err))
        # On ne coche « publié » qu'après l'accusé de réception de Redpanda. Un arrêt entre les deux
        # republiera l'événement : le notifieur reconnaît le doublon grâce à envoye_le.
        if producteur.flush(10) or erreurs:
            raise RuntimeError(f"Redpanda n'a pas confirmé la réception : {erreurs or 'délai dépassé'}")
        conn.execute("UPDATE sport.evenements SET publie_le = now() WHERE id_activite = ANY(%s)",
                     ([id_activite for id_activite, _ in lignes],))
    return len(lignes)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    creer_topics()
    # Idempotence : Redpanda ignore un message renvoyé automatiquement après une coupure réseau.
    producteur = Producer({"bootstrap.servers": SERVEUR, "enable.idempotence": True})
    log.info("Relais démarré vers %s", SERVEUR)
    while True:
        try:
            with connexion("temps_reel") as conn:
                conn.autocommit = True  # chaque lot a sa propre transaction (bloc transaction ci-dessus)
                while True:
                    nb = relayer(conn, producteur)
                    if nb:
                        log.info("%s événement(s) publié(s)", nb)
                    else:
                        time.sleep(1)  # une petite requête par seconde : délai d'environ 1 s, coût négligeable
        except Exception as erreur:
            # Base ou Redpanda indisponible : rien n'est coché, on réessaie plus tard.
            log.warning("Relais en pause 5 s : %s", erreur)
            time.sleep(5)


if __name__ == "__main__":
    main()
