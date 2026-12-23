# Sport Data Solution : avantages sportifs (POC)

Calcule qui a droit à la prime sportive (5 % du salaire brut) et aux 5 journées bien-être, et combien cela coûte.
**État : lot 1.** Les salariés (`data/fictif/`) et les activités sont **fictifs** : les montants n'ont aucune valeur réelle.

## Installation

Il faut Docker et Python 3.12. Commandes PowerShell, depuis la racine du dépôt :

```powershell
Copy-Item .env.example .env          # puis remplacer les trois mots de passe dans .env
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

## Tests

```powershell
.venv\Scripts\python -m pytest
```

La base doit tourner. Les tests annulent leur transaction : les données chargées restent intactes.

## Accès

| Rôle | Droits |
|---|---|
| `admin` | structure de la base et règles métier |
| `pipeline` | écrit salariés, activités et résultats ; lit les règles |
| `powerbi` | lit seulement les vues du schéma `bi` (sans nom, salaire ni prime individuelle) |

Arrêt : `docker compose down`. Les scripts `sql/` ne sont joués que sur une base vide : après les avoir modifiés,
`docker compose down -v` **efface les données** et permet de repartir de zéro.

Les choix techniques sont expliqués dans [docs/decisions.md](docs/decisions.md).
