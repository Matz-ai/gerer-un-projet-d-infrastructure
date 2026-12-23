# Sport Data Solution : avantages sportifs (POC, Option B)

Calcule qui a droit à la prime sportive (5 % du salaire brut) et aux 5 journées bien-être, et combien cela coûte.
**État : lots 1 à 3.** Les salariés viennent des vrais fichiers RH et sportifs ; les activités sont **simulées**.
Les distances domicile-bureau attendent une clé Google Maps : sans elle, aucun trajet n'est validé et
aucune prime n'est versée (68 trajets « à vérifier », 172 482,50 € de prime au maximum).

## Architecture

```mermaid
flowchart LR
  F[Fichiers RH et sport] --> P[(PostgreSQL)]
  S[Simulateur 12 mois] --> P
  N[Nouvelle activité] --> P
  G[Google Maps, clé à créer] -.-> P
  P --> R[Redpanda] --> K[Slack, webhook à créer]
  P -.-> B[Power BI, à faire]
  O[Kestra et Soda, à faire] -.-> P
```

## Installation

Il faut Docker et Python 3.12. Commandes PowerShell, depuis la racine du dépôt :

```powershell
Copy-Item .env.example .env          # puis remplacer les quatre mots de passe dans .env
docker compose up -d --wait
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Les fichiers reçus (`donnees_rh.xlsx`, `donnees_sportives.xlsx`) vont dans `data/raw/`, ou dans le dossier indiqué
par `DOSSIER_DONNEES` dans `.env`. Ils ne sont jamais versionnés.

Base créée au lot 1 : appliquer une fois le script du lot 2, sans perdre les données.

```powershell
docker compose exec postgres psql -U admin -d sport -f /docker-entrypoint-initdb.d/03_vrais_fichiers.sql
```

## Lancement

```powershell
.venv\Scripts\python -m sport.charger_fichiers   # vrais fichiers, après contrôles
.venv\Scripts\python -m sport.trajets            # distances domicile-bureau et écarts
.venv\Scripts\python -m sport.simuler
.venv\Scripts\python -m sport.calculer
```

Chaque commande se relance sans créer de doublon. `simuler` et `calculer` acceptent `--date AAAA-MM-JJ`
(aujourd'hui par défaut) : utiliser la même date pour les deux.

**Contrôles du chargement.** Une anomalie *bloquante* (identifiant absent, en double ou présent d'un seul côté,
salaire non positif, mode de déplacement inconnu, nom ou BU vide) refuse tout le chargement : la base garde le
précédent. Un *avertissement* (date illisible, salaire inhabituel, adresse sans code postal, faute de frappe dans
un sport) est chargé et signalé. Les deux sont listés à l'écran et dans `rh.anomalies_chargement`.
Sur les fichiers reçus le 23/12 : aucune bloquante, 20 avertissements (2 adresses incomplètes, 18 « Runing »).

**Colonnes gardées.** Identifiant, nom et prénom (message Slack), BU (coût par département), salaire (prime),
mode de déplacement et adresse (contrôle du trajet), sport déclaré (simulation). Date de naissance, date
d'embauche, type de contrat et jours de congés sont lues pour être contrôlées, puis **non stockées** : aucune
règle ne s'en sert, et une donnée personnelle inutile est un risque sans bénéfice.

**Trajets.** Pour la marche et le vélo seulement, `sport.trajets` demande la distance à Google Maps (Routes API),
la garde dans `rh.distances_trajet` et ne la redemande plus. Sans `GOOGLE_MAPS_API_KEY`, aucun appel : la distance
reste vide et le trajet « à vérifier ». Les écarts (trop loin ou distance inconnue) se lisent dans la vue
`rh.ecarts_trajet`, avec les seuils de `rh.parametres` :

```powershell
docker compose exec postgres psql -U admin -d sport -c "SELECT * FROM rh.ecarts_trajet"
```

Changer une règle (seul l'administrateur en a le droit), puis relancer `sport.calculer` :

```powershell
docker compose exec postgres psql -U admin -d sport -c "UPDATE rh.parametres SET valeur = 0.07 WHERE cle = 'taux_prime'"
```

Le jeu fictif (`data/fictif/`, `python -m sport.charger_salaries`) sert aux tests. Charger les vrais fichiers le
retire, avec ses activités et résultats.

## Temps réel : une nouvelle activité annoncée sur Slack

```
INSERT activité ─(même transaction, déclencheur)─> sport.evenements ─relais─> Redpanda « activites » ─notifieur─> Slack
                                                                                        └─ illisible ─> « activites.rejets »
```

Lancer le relais et le notifieur, chacun dans son terminal, et les laisser tourner :

```powershell
.venv\Scripts\python -m sport.relais
.venv\Scripts\python -m sport.notifier
```

Démo : une course qui vient de se terminer, puis le recalcul des journées bien-être de la date du jour.

```powershell
.venv\Scripts\python -m sport.nouvelle_activite 90039 --km 10.8 --minutes 46 --commentaire "Reprise du sport :)"
# Activité 3826 enregistrée à 11:38:40. Salarié 90039, 12 derniers mois : 14 -> 15 activités, 0 -> 5 jours bien-être.
```

Options : `--sport "Vélo"` (course à pied par défaut), `--km` à omettre pour l'escalade ou le yoga. Le rapport lit les
vues `bi`, qui montrent aussitôt la nouvelle activité et le nouveau calcul.

**Slack** : sans `SLACK_WEBHOOK_URL` dans `.env`, le notifieur est en **mode à blanc** et écrit le message dans ses logs.
Pour un vrai canal, créer une application Slack avec un webhook entrant (https://api.slack.com/messaging/webhooks)
et coller son adresse dans `.env`, puis relancer le notifieur.

**Seule la saisie en direct est annoncée** : la simulation (`source = 'simulation'`) et toute activité commencée il y a
plus de 2 jours ne créent pas d'événement. Le suivi tient en une requête :

```powershell
docker compose exec postgres psql -U admin -d sport -c "SELECT id_activite, cree_le, publie_le, envoye_le FROM sport.evenements ORDER BY 1 DESC LIMIT 5"
```

Messages mis de côté : `docker compose exec redpanda rpk topic consume activites.rejets --format '%h{%k=%v} | %v\n'`.

Base créée avant le lot 3 : jouer une fois le script du flux, sans effacer les données (et ajouter
`TEMPS_REEL_PASSWORD` dans `.env` avant `docker compose up -d`) :

```powershell
docker compose exec postgres psql -U admin -d sport -f /docker-entrypoint-initdb.d/04_temps_reel.sql
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

La base doit tourner. Les tests annulent leur transaction : les données chargées restent intactes. Google Maps est
remplacé par un faux client : aucun test n'envoie d'adresse. Le test des vrais fichiers est sauté s'ils sont absents.
Redpanda n'est pas nécessaire : un faux producteur et un faux Slack local le remplacent.

## Accès

| Rôle | Droits |
|---|---|
| `admin` | structure de la base et règles métier |
| `pipeline` | écrit salariés, activités, résultats, anomalies et distances ; lit les règles |
| `powerbi` | lit seulement les vues du schéma `bi` (sans nom, adresse, salaire ni prime individuelle) |
| `temps_reel` | relais et notifieur : lit la table des événements et coche leurs dates d'envoi ; aucun accès au schéma `rh` |

Ports, tous sur 127.0.0.1 : PostgreSQL 5433, Redpanda 19092. Arrêt : `docker compose down`. Les scripts `sql/` ne sont joués que sur une base vide : après les avoir modifiés,
`docker compose down -v` **efface les données** et permet de repartir de zéro.

Les choix techniques sont expliqués dans [docs/decisions.md](docs/decisions.md).
