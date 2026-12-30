# Sport Data Solution : avantages sportifs (POC, Option B)

Calcule qui a droit à la prime sportive (5 % du salaire brut) et aux 5 journées bien-être, et combien cela coûte.
**État : les six lots sont faits.** Il reste à brancher Slack et Google Maps, et à ouvrir le rapport : [docs/a-finir.md](docs/a-finir.md).
Les salariés viennent des vrais fichiers RH et sportifs ; les activités sont **simulées**.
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
  P --> V[Vues bi, sans donnée nominative] --> B[Power BI, 4 pages]
  O[Kestra : charger, trajets, calculer] -->|chaque jour| P
  O --> T[Soda : 22 contrôles] --> P
  O -->|échec| K
```

## Installation

Il faut Docker et Python 3.12. Commandes PowerShell, depuis la racine du dépôt :

```powershell
Copy-Item .env.example .env          # puis remplacer les cinq mots de passe dans .env
docker compose up -d --wait          # base, Redpanda, relais, notifieur, Kestra (quelques minutes la première fois)
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Les fichiers reçus (`donnees_rh.xlsx`, `donnees_sportives.xlsx`) vont dans `data/raw/`, ou dans le dossier indiqué
par `DOSSIER_DONNEES` dans `.env`. Ils ne sont jamais versionnés.

**Sans ces fichiers**, 120 salariés fictifs au même format permettent de tout essayer. Écrire
`DOSSIER_DONNEES=./data/fictif/fichiers` dans `.env`, puis lancer :

```powershell
.venv\Scripts\python -m sport.fichiers_fictifs
docker compose up -d --wait          # Kestra lit aussi le nouveau dossier
```

### Mettre à jour une base existante

Les scripts `sql/` ne sont joués seuls que sur une base vide. Sur une base déjà remplie, ce bloc cherche ceux qui
manquent et les joue dans l'ordre, **sans perdre de données**. D'abord compléter `.env` avec les nouvelles variables de
`.env.example`, sinon `docker compose` refuse de démarrer.

```powershell
docker compose up -d --wait postgres
$scripts = docker compose exec -T postgres psql -U admin -d sport -Atc "SELECT fichier FROM (VALUES ('03_vrais_fichiers.sql', 'rh.distances_trajet'), ('04_temps_reel.sql', 'sport.evenements'), ('05_suivi.sql', 'suivi.etapes'), ('06_rapport.sql', 'bi.cout_primes')) v (fichier, repere) WHERE to_regclass(repere) IS NULL ORDER BY fichier"
"À jouer : $scripts"
foreach ($s in $scripts) {
    docker compose exec -T postgres psql -U admin -d sport -v ON_ERROR_STOP=1 -1 -q -f "/docker-entrypoint-initdb.d/$s"
    if ($LASTEXITCODE -ne 0) { "ÉCHEC : $s"; break }
}
docker compose up -d --wait
```

## Premier lancement

Tout en une commande, qui vérifie aussi chaque service et finit par « PRÊT » :

```powershell
.venv\Scripts\python -m sport.demo preparer
```

Ou étape par étape :

```powershell
.venv\Scripts\python -m sport.charger_fichiers   # vrais fichiers, après contrôles
.venv\Scripts\python -m sport.trajets            # distances domicile-bureau et écarts
.venv\Scripts\python -m sport.simuler
.venv\Scripts\python -m sport.calculer
```

Ensuite, Kestra rejoue tout sauf `simuler` chaque matin (voir plus bas).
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

Changer une autre règle que le taux (seul l'administrateur en a le droit), puis lancer `sport.recalculer` :

```powershell
docker compose exec postgres psql -U admin -d sport -c "SELECT * FROM rh.parametres"   # les clés à modifier par UPDATE
```

Le jeu fictif (`data/fictif/`, `python -m sport.charger_salaries`) sert aux tests. Charger les vrais fichiers le
retire, avec ses activités et résultats.

## Orchestration : Kestra

Interface : http://127.0.0.1:8085 (identifiants dans `.env`). Deux flows, versionnés dans `kestra/flows/` :

| Flow | Quand | Étapes |
|---|---|---|
| `pipeline` | chaque jour à 6 h | charger → trajets → calculer → contrôler |
| `surveillance` | tous les quarts d'heure | événements en attente et rejets du temps réel |

- **Lancer à la main** : ouvrir le flow, bouton *Execute*.
- **Panne** : les trois premières étapes font jusqu'à 3 tentatives, à 20 s d'intervalle. Ensuite l'exécution passe en rouge
  (*FAILED*) et une alerte part.
- **Reprendre** : corriger la cause, ouvrir l'exécution, bouton *Restart*. Seule l'étape en échec et les suivantes sont rejouées.
- **Modifier un flow** : changer le fichier, puis `docker compose restart kestra`.

**Le simulateur n'est dans aucun flow.** Il remplace les activités simulées, donc il se lance à la main. Une exécution
planifiée n'efface jamais une activité saisie en direct. Si un salarié qui en a une disparaît du fichier RH, le
chargement est refusé : il s'agit d'un départ ou d'un fichier tronqué, une personne doit le confirmer :

```powershell
.venv\Scripts\python -m sport.charger_fichiers --retirer-partis
```

**Alerte.** Avec `SLACK_WEBHOOK_URL`, un échec envoie sur Slack le flow, l'étape et le lien vers l'exécution, sans le détail
de l'erreur. Sans webhook, le même texte est écrit dans les logs de la tâche `alerter`.

## Tests de données : Soda

22 contrôles dans `soda/`, joués à la fin du pipeline. **Un seul KO fait échouer le flow** et envoie l'alerte. Les
statistiques d'usage de Soda sont coupées et rien ne quitte le poste. À la main : `.venv\Scripts\python -m sport.controler`.

| Contrôle | Pourquoi | Que faire si KO |
|---|---|---|
| **Volumétrie** : 100 à 1000 salariés, au moins 1000 activités | un fichier tronqué ou un import oublié donne un coût faux sans erreur technique | comparer le nombre de lignes au fichier reçu ; base neuve : lancer `sport.simuler` |
| **Doublons** : identifiant unique, pas deux activités au même moment, un résultat par salarié et par date | un doublon compte une prime ou une séance deux fois | supprimer la ligne en trop, puis *Restart* |
| **Dates** : fin après le début et en 24 h au plus, aucune activité future | une date fausse fait entrer ou sortir la séance des 12 mois | corriger la date à la source, puis *Restart* |
| **Distances non négatives** (domicile et activité), vitesse de 100 km/h au plus | une distance fausse valide un trajet ou révèle des mètres lus comme des kilomètres | corriger la saisie ; pour un trajet, vérifier l'adresse |
| **Clés cohérentes** : activité et résultat rattachés à un salarié connu | une ligne orpheline disparaît des totaux sans bruit | recharger le fichier RH ; sinon retirer la ligne orpheline |
| **Champs utiles** : département, mode de déplacement et salaire plausibles (jamais nuls, 1 M€ au plus) | ils décident du droit, du montant et du regroupement | faire corriger le fichier par les RH, puis relancer le flow |
| **Résultat complet** : chaque salarié a un résultat au dernier calcul, taux égal au taux en vigueur | un calcul oublié après un changement montre un ancien coût | relancer le flow |
| **Prime** : non négative, versée seulement si le trajet est validé ; nombre d'activités non négatif | payer un trajet non vérifié est l'erreur la plus coûteuse | ne rien payer ; vérifier la règle dans `sport/calculer.py` |

Les contrôles passent **après** l'écriture : en cas de KO, le résultat est déjà dans la base et dans le rapport. L'alerte
veut dire « ne pas utiliser ces chiffres avant correction ».

## Suivi continu

Deux vues, affichées par la page « Surveillance » du rapport, sans nom ni message d'erreur :

| Vue | Contenu |
|---|---|
| `bi.suivi_etapes` | chaque passage d'étape : flow, début, fin, durée, état, lignes traitées |
| `bi.suivi_temps_reel` | événements en attente, plus ancienne attente, délai d'envoi moyen et maximum, rejets sur 7 jours |

```powershell
docker compose exec postgres psql -U admin -d sport -c "SELECT * FROM bi.suivi_etapes ORDER BY debut DESC LIMIT 10"
docker compose exec postgres psql -U admin -d sport -c "SELECT * FROM bi.suivi_temps_reel"
```

Le flow `surveillance` échoue si un événement attend depuis plus de 5 minutes, ou si un message a été rejeté depuis son
dernier passage. Un même rejet n'alerte qu'une fois.

## Recalcul de l'historique

Une commande recharge les fichiers, change le taux si demandé, recalcule **toutes** les dates connues et affiche
l'avant et l'après :

```powershell
.venv\Scripts\python -m sport.recalculer --taux 7
# AVANT   2026-12-30   5.0%   versée 0.00   en attente 172,482.50   475 jours
# APRÈS   2026-12-30   7.0%   versée 0.00   en attente 241,475.50   475 jours
.venv\Scripts\python -m sport.recalculer --taux 5      # remettre le taux
```

Fichier source modifié : remplacer le fichier dans le dossier, puis `sport.recalculer` sans option (ou *Execute* dans Kestra).
Le montant reste « en attente » tant que Google Maps n'a pas validé les trajets.

## Temps réel : une nouvelle activité annoncée sur Slack

```
INSERT activité ─(même transaction, déclencheur)─> sport.evenements ─relais─> Redpanda « activites » ─notifieur─> Slack
                                                                                        └─ illisible ─> « activites.rejets »
```

Le relais et le notifieur tournent dans Docker et redémarrent seuls. Suivre les messages :

```powershell
docker compose logs -f notifieur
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
et coller son adresse dans `.env`, puis `docker compose up -d`. Les alertes d'échec partent dans le même canal.

**Seule la saisie en direct est annoncée** : la simulation (`source = 'simulation'`) et toute activité commencée il y a
plus de 2 jours ne créent pas d'événement. Le suivi tient en une requête :

```powershell
docker compose exec postgres psql -U admin -d sport -c "SELECT id_activite, cree_le, publie_le, envoye_le FROM sport.evenements ORDER BY 1 DESC LIMIT 5"
```

Messages mis de côté : `docker compose exec redpanda rpk topic consume activites.rejets --format '%h{%k=%v} | %v\n'`.

## Rapport Power BI

Le rapport est versionné en texte dans `powerbi/` (format PBIP) : ouvrir `powerbi/Sport.pbip` avec Power BI Desktop, puis se
connecter avec l'utilisateur `powerbi` et le mot de passe `POWERBI_PASSWORD` de `.env`. Quatre pages :

| Page | Vues lues | Question à laquelle elle répond |
|---|---|---|
| Coût des primes | `bi.cout_primes`, `bi.historique_indicateurs`, `bi.ecarts_trajet` | combien cela coûte, et quels trajets vérifier |
| Jours bien-être | `bi.jours_bien_etre` | qui atteint 15 activités, par département |
| Pratique sportive | `bi.pratique_sportive` | quels sports, combien, et les dernières activités |
| Surveillance | `bi.suivi_etapes`, `bi.suivi_temps_reel` | le pipeline et le temps réel fonctionnent-ils |

**En direct.** Le rapport interroge la base à chaque affichage (DirectQuery). Après `sport.recalculer --taux 7` ou
`sport.nouvelle_activite`, le bouton *Actualiser* suffit.

**Petits groupes.** Montant ÷ taux = salaire. Un département de moins de 5 bénéficiaires est donc fusionné dans « Départements
regroupés », avec un autre s'il le faut pour atteindre 5. Le total reste exact, et une soustraction ne redonne que le groupe
fusionné. Le seuil est la règle `effectif_minimal` de `rh.parametres`.

**Vérifier les chiffres.** Cette commande écrit, page par page, ce que le rapport doit afficher maintenant dans
`powerbi/chiffres_du_jour.md`. Un exemple est dans [powerbi/chiffres_attendus.md](powerbi/chiffres_attendus.md).

```powershell
.venv\Scripts\python -m sport.chiffres_attendus
```

**Limite.** Le projet a été écrit et contrôlé sans Power BI Desktop : schémas JSON officiels, validateur de Microsoft, lecture
du modèle par la bibliothèque de Microsoft, champs comparés à la base. L'ouverture, l'aspect et les calculs DAX restent à
vérifier dans Desktop. En cas de problème : [powerbi/refaire_a_la_main.md](powerbi/refaire_a_la_main.md).

## Tests

```powershell
.venv\Scripts\python -m pytest
```

La base doit tourner. Les tests annulent leur transaction (un seul écrit dans le suivi, puis efface ses lignes) :
les données chargées restent intactes. Google Maps est
remplacé par un faux client : aucun test n'envoie d'adresse. Le test des vrais fichiers est sauté s'ils sont absents.
Redpanda n'est pas nécessaire : un faux producteur et un faux Slack local le remplacent.

## Soutenance

```powershell
.venv\Scripts\python -m sport.demo preparer    # point de départ : taux à 5 %, courses de répétition retirées
.venv\Scripts\python -m sport.demo course      # une course, puis son message
.venv\Scripts\python -m sport.demo remettre    # taux remis à 5 %
.venv\Scripts\python -m sport.livrer           # contrôle les trois livrables et crée le zip à déposer
```

`sport.livrer` refuse s'il manque un livrable, si le support a encore un « À COMPLÉTER », ou si un fichier de données ou un
`.env` se trouve dans `livrables/`.

| Document | Contenu |
|---|---|
| [docs/demo.md](docs/demo.md) | script minuté de la démo |
| [docs/plan-b.md](docs/plan-b.md) | captures à montrer si la démo casse |
| [docs/questions.md](docs/questions.md) | questions probables et réponses courtes |
| [docs/a-finir.md](docs/a-finir.md) | ce qu'il reste à faire avant le dépôt |

## Accès

| Rôle | Droits |
|---|---|
| `admin` | structure de la base et règles métier |
| `pipeline` | Kestra : écrit salariés, activités, résultats, anomalies, distances et suivi ; lit les règles sans pouvoir les changer |
| `powerbi` | lit seulement les vues du schéma `bi` (sans nom, adresse, salaire ni prime individuelle ; petits groupes fusionnés) |
| `temps_reel` | relais et notifieur : lit la table des événements, coche leurs dates d'envoi, note les rejets ; aucun accès au schéma `rh` |

Ports, tous sur 127.0.0.1 : PostgreSQL 5433, Redpanda 19092, Kestra 8085. Arrêt : `docker compose down`.
`docker compose down -v` **efface les données**, activités en direct comprises, et permet de repartir de zéro.

Les choix techniques sont expliqués dans [docs/decisions.md](docs/decisions.md).
