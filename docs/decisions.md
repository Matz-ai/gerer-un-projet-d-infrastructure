# Choix techniques

## Stockage et calcul

J'ai pris PostgreSQL plutôt que Spark et Delta Lake : il y a 161 salariés et moins de 10 000 activités, une requête SQL
suffit. Le taux et les seuils sont dans la table `rh.parametres`, donc on les change sans toucher au code.

Chaque calcul supprime puis réécrit ses résultats dans une seule transaction. On peut le relancer sans créer de doublon.

## Règles à confirmer avec les RH

- « Dans l'année » veut dire les 12 derniers mois, pas l'année civile.
- Un trajet trop long ou de distance inconnue n'est pas refusé : il passe « à vérifier » et rien n'est versé.
- Le nom complet du salarié apparaît dans le message Slack.

## Temps réel

J'ai comparé Debezium et une table d'événements (outbox). Debezium demande un service Java et des droits de réplication
sur la base. Avec l'outbox, un déclencheur écrit l'événement dans la même transaction que l'activité, et un petit script
l'envoie à Redpanda. Si Redpanda ou Slack est arrêté, le message attend. Un doublon reste possible si le notifieur
s'arrête juste après l'envoi à Slack.

## Orchestration et contrôles

Kestra garde l'historique et permet de reprendre à l'étape ratée, ce que cron ne fait pas. Airflow était plus lourd pour
quatre étapes. Les contrôles Soda passent après l'écriture : en cas d'échec, le rapport montre déjà les chiffres
douteux, et l'alerte sert à prévenir de ne pas les utiliser.

## Données personnelles

- La date de naissance, le contrat et les congés sont lus pour contrôle, mais pas enregistrés.
- Chaque service a son propre rôle dans la base. Celui de Power BI ne voit que des vues sans nom ni salaire.
- Prime divisée par taux = salaire. Les départements de moins de 5 bénéficiaires sont donc regroupés.
- Google reçoit l'adresse et le mode de trajet, sans le nom. Chaque trajet n'est demandé qu'une fois.

## Limites

- Aucun test de charge. Avec beaucoup plus d'activités, il faudrait découper la table par mois, puis préparer des
  totaux pour Power BI.
- Slack accepte environ un message par seconde et par canal.
- Si le poste est éteint, personne n'est prévenu. Il faudrait une surveillance extérieure.
- Les activités sont simulées, donc les 475 jours ne sont pas une prévision.
