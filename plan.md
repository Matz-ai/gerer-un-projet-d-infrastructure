# Plan : un lot = une carte, une branche, un résultat vérifiable

- [x] 1. Socle : PostgreSQL sous Docker, schéma, rôles, paramètres, simulateur d'activités, règles métier, tests
- [x] 2. Vrais fichiers RH et sportifs (reçus le 23/12), contrôle des trajets avec Google Maps.
  **Attend la clé Google** (`GOOGLE_MAPS_API_KEY`) : sans elle, les 68 trajets sportifs restent « à vérifier » et la prime à 0.
- [x] 3. Temps réel : nouvelle activité vers Slack (outbox PostgreSQL, Redpanda, notifieur Python), vérifié en mode à blanc
  et avec un faux Slack local. **Attend le webhook** : créer l'application Slack et renseigner `SLACK_WEBHOOK_URL`.
- [ ] 4. Orchestration et monitoring (Kestra), tests de données (Soda), recalcul de l'historique
- [ ] 5. Rapport Power BI
- [ ] 6. README final, support, script de démo, questions de soutenance

Proposition de stack, à valider par Mathieu : outils déjà pratiqués (Docker, PostgreSQL, Redpanda, Kestra), sans Spark
ni Delta Lake car quelques milliers de lignes ne le justifient pas.
