# Consigne : Gérez un projet d'infrastructure (option B, Sport Data Solution)

> Projet 12 du parcours 1039, 70 h supervisées + 70 h personnelles (8 semaines en alternance, 7 mentorats conseillés).
> Source : https://openclassrooms.com/fr/paths/1039/projects/1838/assignment, relue le 23/12/2026 (texte reformulé).

## Contexte
Data engineer chez Sport Data Solution, start-up fondée par Alexandre et Juliette. Juliette veut récompenser les
salariés sportifs et demande un POC de bout en bout avant de l'annoncer.
Objectifs : tester la faisabilité, savoir quelles données recueillir, chiffrer l'impact financier.

## Règles métier (paramètres modifiables, à ne pas coder en dur)
- Prime sportive : 5 % du salaire annuel brut si le trajet domicile-bureau est majoritairement sportif (déclaratif, fichier RH).
- 5 journées bien-être : au moins 15 activités physiques dans l'année, hors travail.
- Contrôle des déclarations : distance domicile vers 1362 Av. des Platanes, 34970 Lattes, avec l'API Google Maps.
  Marche/course : 15 km maximum. Vélo/trottinette/autres : 25 km maximum. Les écarts sont à faire remonter.

## Périmètre
1. Base de données sécurisée (données RH sensibles).
2. Historique simulé façon Strava : 12 derniers mois, plusieurs milliers de lignes, cohérent avec les fichiers RH.
   Champs : ID, ID salarié, date de début, type, distance en mètres (vide si non pertinent, ex. escalade), date de fin, commentaire.
3. Tests de données documentés (distances non négatives, dates valides...) ; Great Expectations ou Soda suggérés.
4. Pipeline ETL.
5. Monitoring : volumétrie et état d'exécution.
6. Rapport Power BI : coût, jours accordés, pratique sportive.
Chaque nouvelle activité publie automatiquement un message Slack (ex. : prénom, sport, distance, durée, encouragement).
L'historique des indicateurs doit pouvoir être recalculé si un taux ou une source change.

## Livrables (zip « Titre_du_projet_(Option B) nom_prénom », déposé 48 h avant la soutenance, 200 Mo maximum)
1. Support de présentation en PDF : `ZINZEN_Mathieu_Option_B_1_support_122026`
2. Lien GitHub avec tout le code : `ZINZEN_Mathieu_Option_B_2_lien_122026` ; « Option B » dans le titre du projet
3. Fichier Power BI (ou équivalent) avec les résultats

## Soutenance (30 min, enregistrée, l'évaluateur joue Juliette)
- 15 min de présentation (refusée sous 10 ou au-delà de 20), démonstration live comprise :
  - changer le pourcentage de la prime et montrer l'évolution ;
  - insérer une nouvelle course, visible dans Slack ET dans le rapport final.
- 10 min de discussion : pertinence des outils, choix face aux défis techniques, scalabilité, qualité des flux.
- 5 min de débrief.

## Compétences évaluées
- Ajuster les requêtes et les paramétrages des pipelines
- Concevoir un système de suivi des flux pour valider leur intégration en continu
- Mettre en place un pipeline automatisé et adapté au besoin

Outils libres. Architecture d'exemple de la note de cadrage, non imposée : PostgreSQL, Debezium, Redpanda, Python vers
Slack, Spark, Delta Lake, Power BI.

## Fichiers fournis
Données RH et données sportives (.xlsx), et la note de cadrage, téléchargés dans `data/raw/` (non versionnés). 161 salariés.
