# Consigne : Gérez un projet d'infrastructure (option B, Sport Data Solution)

> Reformulée le 23/12/2026 depuis une copie publique de l'énoncé (juillet 2025), pas depuis la page OpenClassrooms.
> À confirmer sur la page officielle : que le projet 1838 est bien celui-ci, l'option A, les étapes, les livrables
> exacts et leur nommage, la durée de la soutenance, la page « Présentation globale de la stack ».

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

## Restitution
Support de présentation (architecture, pipeline, monitoring, choix justifiés), démonstration live, rapport Power BI,
dépôt GitHub avec README détaillé. Outils libres : robuste, sécurisé, fonctionnel.
Architecture donnée en exemple, non imposée : PostgreSQL, Debezium, Redpanda, Python vers Slack, Spark, Delta Lake, Power BI.

## Fichiers fournis
Données RH et données sportives (.xlsx), à télécharger sur la page OpenClassrooms dans `data/raw/` (non versionnés).
