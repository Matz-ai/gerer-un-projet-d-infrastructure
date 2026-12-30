# Refaire le rapport à la main

À utiliser seulement si `Sport.pbip` ne s'ouvre pas, ou s'ouvre mal.
Si une seule page ou un seul visuel est cassé, ne refaire que lui.

## 1. Se connecter

1. Power BI Desktop, rapport vide, *Accueil > Obtenir les données > Base de données PostgreSQL*.
2. Serveur `127.0.0.1:5433` (le port est `POSTGRES_PORT` dans `.env`), base `sport`, mode **DirectQuery**.
3. Onglet *Base de données* : utilisateur `powerbi`, mot de passe `POWERBI_PASSWORD` du fichier `.env`.
4. Si Power BI propose une connexion non chiffrée : accepter. La base n'est joignable que depuis ce PC.
5. Cocher les huit vues ci-dessous, *Charger*, puis renommer chaque table (clic droit, *Renommer*).

| Vue PostgreSQL | Nom de la table |
|---|---|
| `bi.departements` | `Departements` |
| `bi.cout_primes` | `Primes` |
| `bi.historique_indicateurs` | `Historique` |
| `bi.ecarts_trajet` | `Ecarts` |
| `bi.jours_bien_etre` | `JoursBienEtre` |
| `bi.pratique_sportive` | `Pratique` |
| `bi.suivi_etapes` | `Etapes` |
| `bi.suivi_temps_reel` | `TempsReel` |

## 2. Relier les tables

Vue *Modèle* : supprimer les relations créées toutes seules, puis en créer trois, plusieurs à un, filtre à sens unique :

- `JoursBienEtre[departement]` vers `Departements[departement]`
- `Pratique[departement]` vers `Departements[departement]`
- `Ecarts[departement]` vers `Departements[departement]`

`Primes` reste seule, exprès : ses petits départements sont regroupés, un filtre par département donnerait un total faux.

Dans `JoursBienEtre`, sélectionner `tranche`, puis *Outils de colonne > Trier par colonne > ordre_tranche*.

## 3. Créer les mesures

Clic droit sur la table, *Nouvelle mesure*, coller la ligne. Si Power BI refuse les virgules, les remplacer par des
points-virgules (réglage *Options > Paramètres régionaux > Séparateurs DAX*).

**Primes**

```dax
Prime versée = IF([Primes versées] = 0, 0, CALCULATE(SUM(Primes[montant]), Primes[statut] = "Versée"))
Prime en attente = IF([Trajets à vérifier] = 0, 0, CALCULATE(SUM(Primes[montant]), Primes[statut] = "En attente"))
Coût = SUM(Primes[montant])
Coût maximal = IF(COUNTROWS(Primes) = COUNT(Primes[montant]), SUM(Primes[montant]))
Primes versées = COALESCE(CALCULATE(SUM(Primes[nb_salaries]), Primes[statut] = "Versée"), 0)
Trajets à vérifier = COALESCE(CALCULATE(SUM(Primes[nb_salaries]), Primes[statut] = "En attente"), 0)
```

**Historique**

```dax
Taux de prime = CALCULATE(MAX(Historique[taux_applique]), Historique[dernier_calcul] = "oui")
Dernier calcul = MAX(Historique[calcule_le])
Versée (arrondie) = SUM(Historique[cout_primes_arrondi])
En attente (arrondie) = SUM(Historique[cout_en_attente_arrondi])
```

**Ecarts**

```dax
Titre des écarts = IF([Trajets à vérifier] = 0, "Trajets à vérifier : aucun, tous les trajets sont validés", "Trajets à vérifier par les RH : " & [Trajets à vérifier])
```

**JoursBienEtre**

```dax
Jours accordés = SUM(JoursBienEtre[jours_bien_etre])
Salariés = COUNTROWS(JoursBienEtre)
Bénéficiaires des jours = COALESCE(CALCULATE(COUNTROWS(JoursBienEtre), JoursBienEtre[jours_bien_etre] > 0), 0)
Part de bénéficiaires = DIVIDE([Bénéficiaires des jours], [Salariés])
Proches du seuil = COALESCE(CALCULATE(COUNTROWS(JoursBienEtre), JoursBienEtre[seances_manquantes] >= 1, JoursBienEtre[seances_manquantes] <= 5), 0)
```

**Pratique**

```dax
Activités = COUNTROWS(Pratique)
Pratiquants = DISTINCTCOUNT(Pratique[id_salarie])
Distance totale (km) = SUM(Pratique[distance_km])
Heures de sport = DIVIDE(SUM(Pratique[duree_min]), 60)
Saisies en direct = COALESCE(CALCULATE(COUNTROWS(Pratique), Pratique[origine] = "Saisie en direct"), 0)
```

**Etapes**

```dax
Passages = COUNTROWS(Etapes)
Échecs sur 7 jours = COALESCE(CALCULATE(COUNTROWS(Etapes), Etapes[etat] IN {"Échouée", "Interrompue"}, Etapes[age_jours] < 7), 0)
Dernier passage = MAX(Etapes[debut])
```

**TempsReel**

```dax
Messages en attente = SUM(TempsReel[attente_redpanda]) + SUM(TempsReel[attente_slack])
Rejets sur 7 jours = SUM(TempsReel[rejets_7j])
Délai moyen (s) = MAX(TempsReel[delai_moyen_7j_s])
```

Formats (*Outils de mesure*) : `€` pour les primes et les coûts, `%` avec une décimale pour le taux et la part,
date et heure pour *Dernier calcul* et *Dernier passage*, nombre entier pour le reste.

## 4. Construire les pages

Une carte = un visuel *Carte* avec une seule mesure. Pour chaque tableau, choisir *Ne pas résumer* sur les nombres.

**Page 1, Coût des primes**

| Visuel | Champs |
|---|---|
| 6 cartes | Prime versée, Primes versées, Taux de prime, Prime en attente, Trajets à vérifier, Dernier calcul |
| Barres empilées « Coût par département » | axe `Primes[departement]`, légende `Primes[statut]`, valeur Coût |
| Barres « Bénéficiaires par département » | axe `Primes[departement]`, valeur Primes versées |
| Colonnes empilées « Coût à chaque date de calcul » | axe `Historique[date_reference]`, valeurs Versée (arrondie) et En attente (arrondie) |
| Tableau, titre = mesure Titre des écarts | `Ecarts` : id_salarie, departement, mode, distance_km, distance_max_km, motif |

**Page 2, Jours bien-être**

| Visuel | Champs |
|---|---|
| Segment, liste déroulante | `Departements[departement]` |
| 4 cartes | Jours accordés, Bénéficiaires des jours, Part de bénéficiaires, Proches du seuil |
| Barres « Jours accordés par département » | axe `Departements[departement]`, valeur Jours accordés |
| Barres « Part des salariés qui y ont droit » | axe `Departements[departement]`, valeur Part de bénéficiaires |
| Colonnes « Salariés par nombre d'activités » | axe `JoursBienEtre[tranche]`, valeur Salariés |

**Page 3, Pratique sportive**

| Visuel | Champs |
|---|---|
| Segment, liste déroulante | `Departements[departement]` |
| 5 cartes | Activités, Pratiquants, Distance totale (km), Heures de sport, Saisies en direct |
| Barres « Activités par sport » | axe `Pratique[type_sport]`, valeur Activités |
| Colonnes « Activités par mois » | axe `Pratique[mois]`, valeur Activités, tri par mois croissant |
| Tableau « Dernières activités » | `Pratique` : date_debut, departement, type_sport, distance_km, duree_min, origine ; tri par date_debut décroissante |

**Page 4, Surveillance**

| Visuel | Champs |
|---|---|
| 5 cartes | Échecs sur 7 jours, Messages en attente, Rejets sur 7 jours, Délai moyen (s), Dernier passage |
| Colonnes empilées « Passages d'étapes par jour » | axe `Etapes[jour]`, légende `Etapes[etat]`, valeur Passages |
| Tableau « Détail des passages » | `Etapes` : debut, flux, etape, etat, lignes, duree_s ; tri par debut décroissant |

Couleurs : bandeau `#13293d`, versée `#1f6fb2`, en attente `#e07b39` ; réussie `#2e9e5b`, échouée `#d03b3b`, interrompue `#f2b134`.

## 5. Vérifier

`.venv\Scripts\python -m sport.chiffres_attendus`, puis comparer chaque carte à `powerbi/chiffres_du_jour.md`.
