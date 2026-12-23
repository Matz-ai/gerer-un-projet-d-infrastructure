# Sport Data Solution : avantages sportifs (POC)

Calcule qui a droit à la prime sportive (5 % du salaire brut) et aux 5 journées bien-être, et combien cela coûte.
**État : lots 1 et 3.** Les salariés (`data/fictif/`) et les activités sont **fictifs** : les montants n'ont aucune valeur réelle.

## Installation

Il faut Docker et Python 3.12. Commandes PowerShell, depuis la racine du dépôt :

```powershell
Copy-Item .env.example .env          # puis remplacer les quatre mots de passe dans .env
docker compose up -d --wait
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Lancement

```powershell
.venv\Scripts\python -m sport.charger_salaries
.venv\Scripts\python -m sport.simuler
.venv\Scripts\python -m sport.calculer
```

Chaque commande se relance sans créer de doublon. `simuler` et `calculer` acceptent `--date AAAA-MM-JJ`
(aujourd'hui par défaut) : utiliser la même date pour les deux.

Changer une règle (seul l'administrateur en a le droit), puis relancer `sport.calculer` :

```powershell
docker compose exec postgres psql -U admin -d sport -c "UPDATE rh.parametres SET valeur = 0.07 WHERE cle = 'taux_prime'"
```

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
docker compose exec postgres psql -U admin -d sport -f /docker-entrypoint-initdb.d/03_temps_reel.sql
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

La base doit tourner (Redpanda n'est pas nécessaire : un faux producteur et un faux Slack local le remplacent). Les tests annulent leur transaction : les données chargées restent intactes.

## Accès

| Rôle | Droits |
|---|---|
| `admin` | structure de la base et règles métier |
| `pipeline` | écrit salariés, activités et résultats ; lit les règles |
| `powerbi` | lit seulement les vues du schéma `bi` (sans nom, salaire ni prime individuelle) |
| `temps_reel` | relais et notifieur : lit la table des événements et coche leurs dates d'envoi ; aucun accès au schéma `rh` |

Ports, tous sur 127.0.0.1 : PostgreSQL 5433, Redpanda 19092. Arrêt : `docker compose down`. Les scripts `sql/` ne sont joués que sur une base vide : après les avoir modifiés,
`docker compose down -v` **efface les données** et permet de repartir de zéro.

Les choix techniques sont expliqués dans [docs/decisions.md](docs/decisions.md).
