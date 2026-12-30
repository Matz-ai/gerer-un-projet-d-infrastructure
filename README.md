# Sport Data Solution : avantages sportifs

Projet 12 du parcours Data Engineer d'OpenClassrooms, option B.

L'entreprise veut récompenser les salariés qui font du sport :

- une prime de 5 % du salaire brut pour ceux qui viennent à pied (15 km maximum) ou à vélo (25 km maximum) ;
- 5 jours de bien-être par an à partir de 15 activités sur 12 mois.

Ce POC calcule qui y a droit et combien ça coûte. Avec les fichiers reçus : 68 primes pour 172 482,50 € par an,
et 475 jours de bien-être. Les activités sportives sont simulées.

## Architecture

```mermaid
flowchart LR
  F[Fichiers RH et sport] --> P[(PostgreSQL)]
  G[Google Maps] -->|distances| P
  A[Activités sportives] --> P
  P --> R[Redpanda] --> S[Slack]
  P --> B[Power BI]
  K[Kestra + Soda] -->|tous les jours à 6 h| P
```

- PostgreSQL stocke les données et fait les calculs. Les règles (taux, seuils) sont dans une table.
- Kestra lance chaque matin : chargement des fichiers, distances, calcul des droits, contrôles. Un échec envoie une alerte Slack.
- Soda vérifie 22 règles sur les données (doublons, dates, volumes, montants).
- Chaque nouvelle activité passe par Redpanda, puis un message est publié sur Slack.
- Power BI lit des vues sans nom, adresse ni salaire.

![Page Coût du rapport](docs/rapport.png)

## Installation

Il faut Docker et Python 3.12.

```powershell
Copy-Item .env.example .env      # puis choisir les mots de passe
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Placer `donnees_rh.xlsx` et `donnees_sportives.xlsx` dans `data/raw/`. Pour essayer sans ces fichiers, mettre
`DOSSIER_DONNEES=./data/fictif/fichiers` dans `.env` et créer des salariés fictifs :

```powershell
.venv\Scripts\python -m sport.fichiers_fictifs
```

Puis tout démarrer et charger :

```powershell
.venv\Scripts\python -m sport.demo preparer
```

La clé Google Maps et le webhook Slack sont facultatifs. Sans clé, les primes restent « en attente ». Sans webhook,
les messages s'affichent dans les logs du conteneur `notifieur`.

## Utilisation

| Je veux | Commande |
|---|---|
| Changer le taux et tout recalculer | `.venv\Scripts\python -m sport.recalculer --taux 7` |
| Ajouter une course et voir le message Slack | `.venv\Scripts\python -m sport.demo course` |
| Lancer les contrôles de données | `.venv\Scripts\python -m sport.controler` |
| Lancer les tests | `.venv\Scripts\python -m pytest` |

Kestra est sur http://127.0.0.1:8085. Après un échec, le bouton *Restart* reprend à l'étape en erreur.

Le rapport s'ouvre avec `powerbi/Sport.pbip`, utilisateur `powerbi`, mot de passe dans `.env`.

## Dossiers

| Dossier | Contenu |
|---|---|
| `sql/` | tables, droits et vues |
| `sport/` | scripts Python |
| `kestra/`, `soda/` | orchestration et contrôles |
| `powerbi/` | rapport |
| `tests/` | tests |

Mes choix techniques et les limites du projet sont dans [docs/decisions.md](docs/decisions.md).
