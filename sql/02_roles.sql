-- Les mots de passe viennent de l'environnement du conteneur, jamais du dépôt.
\getenv mdp_pipeline PIPELINE_PASSWORD
\getenv mdp_powerbi POWERBI_PASSWORD
CREATE ROLE pipeline LOGIN PASSWORD :'mdp_pipeline';
CREATE ROLE powerbi  LOGIN PASSWORD :'mdp_powerbi';

-- Par défaut, tout rôle peut se connecter à la base : on retire puis on accorde au cas par cas.
REVOKE ALL ON DATABASE sport FROM PUBLIC;
GRANT CONNECT ON DATABASE sport TO pipeline, powerbi;

-- Pipeline : écrit les données, mais ne modifie ni la structure ni les règles métier.
GRANT USAGE ON SCHEMA rh, sport TO pipeline;
GRANT SELECT, INSERT, UPDATE ON rh.salaries TO pipeline;
GRANT SELECT, INSERT, DELETE ON sport.activites, rh.eligibilite TO pipeline;
GRANT SELECT ON rh.parametres TO pipeline;

-- Power BI : uniquement les vues, qui lisent les tables avec les droits de leur propriétaire.
GRANT USAGE ON SCHEMA bi TO powerbi;
GRANT SELECT ON ALL TABLES IN SCHEMA bi TO powerbi;
