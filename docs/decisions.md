# Décisions du lot 1

**PostgreSQL 16 sous Docker**
Choix : une base relationnelle, car les données sont liées et demandent des droits fins ; Docker rend l'installation reproductible.
Écarté : Spark et Delta Lake, inutiles pour quelques milliers de lignes ; SQLite, qui n'a pas de rôles.

**Port 5433, sur 127.0.0.1 seulement**
Choix : la base RH n'est pas joignable depuis le réseau, et le port 5432 est souvent déjà pris.
Écarté : la syntaxe habituelle `5432:5432`, qui écoute sur toutes les interfaces.

**Trois schémas et trois rôles**
Choix : chaque rôle a le minimum utile ; un mot de passe Power BI volé ne donne ni les noms ni les salaires.
Écarté : un seul compte administrateur, plus simple mais sans aucune barrière.

**Pas de prime individuelle dans Power BI**
Choix : coût par département, car prime ÷ taux = salaire. Limite : un département avec un seul bénéficiaire révèle encore le sien.
Écarté : montrer le montant par personne ; masquer les petits groupes reste à décider au lot 5.

**Règles métier dans une table**
Choix : on change une valeur puis on relance ; le taux utilisé est gardé avec chaque résultat.
Écarté : des constantes dans le code, qui obligeraient à passer par un développeur.

**Calcul en une requête SQL**
Choix : les données sont déjà en base, une requête suffit et les salaires n'en sortent pas.
Écarté : pandas, qui ferait un aller-retour des données pour le même résultat.

**Relance : supprimer puis réinsérer, dans une transaction**
Choix : pas de doublon, et si le calcul échoue l'ancien résultat reste en place.
Écarté : `ON CONFLICT DO UPDATE`, qui laisserait la ligne d'un salarié retiré du fichier.

**Trajet trop long ou distance inconnue : « à vérifier », prime à 0**
Choix : on signale l'écart aux RH et on ne paie rien avant leur réponse. Pile 15 ou 25 km est accepté (« maximum »). **À valider avec Juliette.**
Écarté : refuser automatiquement (l'erreur peut venir de l'adresse) ou payer quand même (coût gonflé).

**« Dans l'année » = 12 mois glissants**
Choix : les 12 mois finissant à la date de calcul, comme l'historique demandé. **À valider avec Juliette.**
Écarté : l'année civile, presque vide en janvier.

**Simulateur à graine fixe**
Choix : même graine, mêmes salariés et même date donnent les mêmes activités, donc une démo reproductible. La durée découle de la distance et de la vitesse.
Écarté : Faker ou un tirage libre, qui donneraient des vitesses absurdes.

**Tests sur la vraie base, transaction annulée**
Choix : on teste le vrai SQL, les vraies contraintes et les vrais droits.
Écarté : une fausse base simulée en Python, qui ne prouverait rien sur le SQL.

# Décisions du lot 2

**Anomalie bloquante = rien n'est chargé**
Choix : un identifiant, un salaire ou un mode faux fausse la prime ; la base garde le chargement précédent et la liste dit quoi corriger.
Écarté : charger les lignes saines et sauter les autres, ce qui ferait disparaître un salarié sans bruit.

**Avertissement = chargé mais signalé**
Choix : dates, adresse sans code postal, salaire inhabituel ou « Runing » (lu « Course à pied ») n'empêchent pas le calcul ; chaque cas est listé à chaque chargement.
Écarté : corriger en silence, ou tout bloquer pour une date de naissance qui ne sert à rien.

**Colonnes RH gardées : le strict nécessaire**
Choix : identifiant, nom, prénom, BU, salaire, mode, adresse ; naissance, embauche, contrat et congés sont contrôlés puis jetés (minimisation RGPD).
Écarté : tout charger « au cas où », une fuite exposerait des données sans usage.

**Le fichier fait foi**
Choix : un salarié absent du fichier, et le jeu fictif, sont retirés avec leurs activités et résultats, dans la même transaction.
Écarté : `ON CONFLICT` seul, qui laisserait des salariés partis ou fictifs dans le calcul.

**Aucune activité simulée pour les 66 salariés sans sport**
Choix : la simulation suit le déclaratif ; inventer des séances leur donnerait des journées bien-être sans fondement. Une vraie activité (lot 3) reste possible.
Écarté : quelques séances au hasard (choix du lot 1), qui gonflait le nombre de journées accordées.

**Google Maps Routes API, derrière une petite interface**
Choix : la Distance Matrix historique n'est plus ouverte aux nouveaux projets ; la classe n'a qu'une méthode, un faux client la remplace en test.
Écarté : appeler Google directement dans le calcul, intestable sans clé et sans réseau.

**Cache des distances par adresse et mode**
Choix : chaque trajet n'est payé qu'une fois, « aucun itinéraire » compris ; une adresse modifiée est recalculée.
Écarté : un cache par salarié, qui garderait une distance fausse après un déménagement.

**Sans clé : distance vide, trajet « à vérifier »**
Choix : on ne verse rien sur une distance qu'on ne connaît pas ; seuls marche et vélo sont contrôlés, la voiture ne coûte pas d'appel.
Écarté : une distance à vol d'oiseau par géocodage, qui enverrait quand même les adresses à un service et sous-estimerait le trajet.

# Décisions du lot 3 : nouvelle activité vers Slack

**Debezium ou table outbox ? Outbox + petit relais Python**

| | Debezium (CDC, architecture d'exemple) | Outbox `sport.evenements` + relais Python |
|---|---|---|
| Ce qu'il faut lancer | Kafka Connect (Java, ~1 Go de mémoire) + configuration JSON du connecteur | un script Python de 50 lignes |
| Réglage de PostgreSQL | `wal_level=logical`, un slot de réplication qui fait gonfler le disque si Debezium s'arrête | aucun |
| Droits | attribut `REPLICATION`, large, et une publication à restreindre pour ne pas diffuser les salaires | `temps_reel` ne voit que la table des événements |
| Historique simulé (3 800 lignes) | capté aussi : filtre à ajouter dans le connecteur ou le consommateur | filtré à la source par le déclencheur |
| Contenu | la ligne brute (`id_salarie`, pas de prénom) : le consommateur doit relire la base RH | choisi dans le déclencheur, sans donnée sensible |
| Délai | quasi immédiat | ~1 s (le relais interroge la table chaque seconde) |
| Suivi | métriques de Kafka Connect | une requête SQL : `publie_le` et `envoye_le` vides = en retard |

Choix : l'outbox. L'événement est écrit **dans la même transaction** que l'activité : impossible d'avoir l'une sans
l'autre, même si Redpanda est arrêté. Moins de pièces, moins de droits, et le filtre est au plus près de la donnée.
Écarté : Debezium, qui reste l'évolution naturelle : son « Outbox Event Router » sait lire cette même table, il
remplacerait le relais sans toucher au déclencheur ni au notifieur. Limite : seules les insertions sont annoncées.

**Pas de message pour l'historique**
Choix : le déclencheur ne réagit qu'aux activités `source = 'reel'` commencées il y a moins de 2 jours. La simulation
et un import tardif d'activités anciennes (vrais fichiers) restent silencieux.
Écarté : filtrer dans le notifieur, qui ferait quand même transiter des milliers d'événements.

**Au moins une fois, doublons repérés**
Choix : le relais ne coche `publie_le` qu'après l'accusé de réception de Redpanda ; le notifieur ne valide sa position
qu'après Slack et coche `envoye_le`. Un arrêt à n'importe quel moment fait rejouer le message, et `envoye_le` empêche
de le reposter. **Limite** : un arrêt dans les quelques millisecondes entre la réponse de Slack et l'écriture de
`envoye_le` donne un doublon, car un webhook Slack n'a pas de clé anti-doublon.
Écarté : « au plus une fois » (valider avant d'envoyer), qui perdrait le message en cas de panne.

**Slack en panne : on attend, dans l'ordre**
Choix : le notifieur revient sur le message et réessaie après 1, 2, 4… jusqu'à 60 s. Une panne Slack touche tous les
messages : passer au suivant ne servirait à rien et mélangerait l'ordre.
Écarté : abandonner après quelques essais, qui perdrait des messages.

**Message illisible : mis de côté**
Choix : JSON invalide, champ manquant, dates incohérentes ou activité inconnue de la base partent dans le topic
`activites.rejets` avec la raison en en-tête ; le flux continue.
Écarté : bloquer le flux, ou ignorer le message sans trace.

**Ce que Slack reçoit**
Choix : prénom, nom, sport, distance, durée, commentaire, comme les exemples de la note de cadrage. Ni salaire, ni
département, ni mode de transport. Le commentaire est échappé : `<!channel>` écrit par un salarié n'alerte personne.
Écarté : le prénom seul (plus discret, à trancher avec Juliette si besoin, une ligne à changer dans le déclencheur).

**Sans webhook : mode à blanc**
Choix : `SLACK_WEBHOOK_URL` vide écrit le message dans les logs ; les tests utilisent un faux Slack local.
Écarté : un webhook de test dans le dépôt, qui serait un secret publié.

**Redpanda en un seul nœud, une partition**
Choix : quelques messages par jour, et l'ordre des activités est conservé. Pour monter en charge : plusieurs
partitions avec l'identifiant du salarié comme clé (ordre gardé par salarié) et plusieurs notifieurs dans le même groupe.
Écarté : un cluster de trois nœuds, sans objet pour un POC.
