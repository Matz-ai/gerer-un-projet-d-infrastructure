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

# Décisions du lot 4 : orchestration, surveillance, tests de données

**Kestra**
Choix : flows en YAML versionnés, relances, historique et bouton de reprise fournis, dans un seul conteneur.
Écarté : cron, qui n'a ni reprise ni historique ; Airflow, plus lourd (plusieurs services) pour quatre étapes.

**Les commandes tournent dans le conteneur Kestra**
Choix : image légère avec Python ajouté ; une seule image à construire.
Écarté : un conteneur par tâche, qui demande de donner à Kestra l'accès à Docker, donc à tout le poste.

**Kestra garde son historique dans sa propre base (H2)**
Choix : si PostgreSQL tombe, Kestra peut encore montrer l'échec et alerter.
Écarté : le ranger dans la base du projet, qui ferait tomber la surveillance avec ce qu'elle surveille. En production : une base PostgreSQL à part.

**Le simulateur reste hors des flows**
Choix : il fabrique un historique de démo, une fois, à la main ; un test vérifie qu'aucune exécution planifiée n'efface une activité en direct.
Écarté : le mettre en première étape, qui changerait l'historique chaque matin.

**Salarié disparu du fichier avec une activité en direct : confirmation**
Choix : le chargement est refusé tant qu'une personne n'a pas lancé `--retirer-partis` ; une saisie réelle ne se recrée pas.
Écarté : appliquer « le fichier fait foi » (lot 2) sans condition, un fichier tronqué effacerait des saisies.

**Relances : pas sur les contrôles**
Choix : 3 tentatives à 20 s pour charger, trajets et calculer, car une coupure se règle souvent seule.
Écarté : relancer aussi les contrôles, une donnée fausse le reste ; on perdrait une minute avant l'alerte.

**Soda Core**
Choix : des contrôles lisibles en YAML, joués en SQL dans la base, donc sans sortir de donnée RH. Statistiques d'usage coupées dans le code.
Écarté : Great Expectations, plus de code pour 22 contrôles ; des tests pytest, qui vérifient le code et non les données du jour.

**Contrôler après l'écriture**
Choix : simple, et un KO est visible tout de suite. **Limite** : le rapport montre déjà le résultat douteux.
Écarté : écrire dans des tables d'attente puis publier si tout est OK, la bonne suite si le rapport sert à payer.

**Recalculer toutes les dates**
Choix : le volume le permet (322 résultats en moins d'une seconde) et rien ne reste à l'ancien taux.
Limite : le taux, les salaires et les salariés d'aujourd'hui s'appliquent aussi au passé ; pour garder « ce qui a été payé », il faudrait dater les règles.
Écarté : ne recalculer que la dernière date, qui laisserait deux taux dans le même graphique.

**Prime « en attente » gardée à part**
Choix : sans clé Google la prime versée vaut 0 à tous les taux ; le montant en attente rend l'effet du taux visible sans rien promettre.
Écarté : compter ces trajets comme validés.

**Table de suivi en plus de Kestra**
Choix : `suivi.etapes` se lit en SQL et dans Power BI, avec le nombre de lignes. Si PostgreSQL est arrêté, l'échec n'est que dans Kestra.
Écarté : Prometheus et Grafana, deux services de plus pour quelques mesures par jour.

**Alerte sans le détail de l'erreur**
Choix : flow, étape et lien ; une erreur SQL peut citer un nom ou un salaire, et un canal Slack est lu par beaucoup de monde.
Écarté : coller le message d'erreur. Limite : si Kestra ou le poste est arrêté, personne n'alerte ; il faudrait une surveillance extérieure.

**Relais et notifieur en services Docker**
Choix : démarrés avec le reste, relancés seuls, une seule image Python.
Écarté : deux terminaux ouverts, qu'une fermeture de session arrête sans bruit.

**Petits groupes fusionnés dans le rapport**
Choix : moins de 5 bénéficiaires, le département rejoint « Départements regroupés », qui compte toujours 5 personnes ou plus. Le total reste exact.
Écarté : cacher la case, car « total - cases visibles » redonne le montant ; arrondir partout, ce qui fausse le coût annoncé.
Limites : comparer deux totaux exacts avant et après la validation d'un seul trajet donne la prime de la personne ; un groupe de 5 dont les salaires sont proches donne un ordre de grandeur.

**Masquage dans la base, pas dans Power BI**
Choix : le rôle `powerbi` ne peut pas lire le détail, même en modifiant le rapport. Les montants par date sont arrondis au millier.
Écarté : une mesure DAX qui masque ; la donnée serait quand même arrivée sur le poste.

**DirectQuery**
Choix : chaque affichage interroge la base, donc un taux ou une course se voit après *Actualiser*, et le fichier ne contient aucune donnée RH.
Écarté : l'import, plus rapide mais avec une copie des données dans le `.pbix`. Limite : base arrêtée, rapport vide.

**Rapport en texte (PBIP)**
Choix : modèle et pages relus et testés comme du code ; pytest vérifie que chaque champ existe dans la base.
Écarté : versionner le `.pbix`, un fichier binaire où l'on ne voit pas ce qui a changé.

**Chiffres attendus calculés en SQL**
Choix : mêmes vues et même rôle que le rapport, mais un autre calcul ; un écart signale une erreur de mesure ou de filtre.
Écarté : vérifier à l'œil que « ça a l'air juste ».

## Lot 6 : soutenance

**Une commande pour préparer la démo**
Choix : `sport.demo preparer` remet le même point de départ et compare les chiffres à ceux du support.
Écarté : une liste d'étapes à la main, où l'on oublie une course de répétition ou un taux à 7 %.

**Captures avec des salariés fictifs**
Choix : 120 salariés inventés, au format des vrais fichiers. Le dépôt est public.
Écarté : flouter de vraies captures, où un nom peut échapper.

**Un zip qui refuse**
Choix : seuls les trois fichiers de la consigne entrent dans le zip, et tout fichier inattendu bloque.
Écarté : zipper le dossier entier, au risque d'y laisser des données RH.

## Scalabilité : que se passe-t-il si le volume grandit ?

**Volume actuel.** 161 salariés, 8 786 activités, un pipeline d'environ 2 s. Un seul serveur suffit largement.

**Dix fois plus de salariés.** Rien à changer dans l'architecture : le calcul est une requête SQL dans la base. Il faut relever
le plafond du contrôle de volumétrie (1000 salariés). Le premier frein est Google Maps (coût et quota), déjà limité par le cache.

**Des millions d'activités.** Dans l'ordre : découper `sport.activites` par mois, ne recalculer que les dates touchées,
puis donner à Power BI des tables déjà agrégées. Spark ne se justifie que si une seule machine ne suffit plus.

**Beaucoup d'activités en direct.** L'outbox encaisse un pic sans rien perdre : les messages attendent. Pour aller plus vite :
plusieurs partitions Redpanda avec le salarié comme clé, plusieurs notifieurs dans le même groupe, Debezium à la place du
relais. Le vrai plafond est Slack, environ un message par seconde et par canal : il faudrait regrouper les messages.

**Plus de flows.** Kestra sur sa base PostgreSQL, avec des exécuteurs séparés. **Non mesuré** : aucun test de charge n'a été fait.

## Qualité des flux : comment sait-on que les données sont justes ?

1. **À l'entrée** : les anomalies bloquantes refusent tout le fichier, la base garde le précédent.
2. **Dans la base** : clés, contraintes et transactions ; un calcul interrompu ne laisse rien à moitié.
3. **À la sortie** : 22 contrôles Soda, un KO fait échouer le flow.
4. **En temps réel** : message illisible mis de côté et compté, doublon repéré, attente de plus de 5 minutes signalée.
5. **Relance sans risque** : chaque étape peut être rejouée sans doublon, donc *Restart* est toujours permis.
6. **Trace** : début, fin, état et lignes de chaque étape, anomalies de chaque chargement, taux gardé avec chaque résultat.

Ce que cela ne garantit pas : une valeur plausible mais fausse (un salaire mal saisi) passe. Seules les RH peuvent la voir.
`suivi.etapes` grossit d'une centaine de lignes par jour, sans purge pour l'instant.
