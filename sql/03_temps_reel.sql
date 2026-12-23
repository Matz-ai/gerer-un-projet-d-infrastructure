-- Lot 3 : chaque nouvelle activité réelle produit un événement, écrit dans la même transaction (« outbox »).
-- Le relais Python le pousse dans Redpanda, le notifieur l'envoie sur Slack.
\getenv mdp_temps_reel TEMPS_REEL_PASSWORD

CREATE TABLE sport.evenements (
    id_activite    bigint PRIMARY KEY,           -- une activité = un événement : sert aussi de clé anti-doublon
    contenu        jsonb NOT NULL,               -- figé à l'insertion : ni salaire, ni adresse, ni département
    cree_le        timestamptz NOT NULL DEFAULT clock_timestamp(),
    publie_le      timestamptz,                  -- vide = pas encore dans Redpanda
    envoye_le      timestamptz                   -- vide = pas encore sur Slack
);
-- Le relais ne cherche que les événements en attente : l'index reste minuscule.
CREATE INDEX ON sport.evenements (id_activite) WHERE publie_le IS NULL;

CREATE FUNCTION sport.creer_evenement() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO sport.evenements (id_activite, contenu)
    SELECT NEW.id_activite, jsonb_build_object(
               'id_activite', NEW.id_activite, 'prenom', s.prenom, 'nom', s.nom,
               'type_sport', NEW.type_sport, 'distance_m', NEW.distance_m,
               'date_debut', NEW.date_debut, 'date_fin', NEW.date_fin,
               'commentaire', NEW.commentaire, 'cree_le', clock_timestamp())
    FROM rh.salaries s WHERE s.id_salarie = NEW.id_salarie;
    RETURN NULL;
END $$;

-- Filtre à la source : l'historique simulé (source 'simulation') et les imports anciens ne déclenchent rien.
-- 2 jours : marge large, qui absorbe aussi l'écart entre l'heure de Paris et l'heure UTC du serveur.
CREATE TRIGGER nouvelle_activite AFTER INSERT ON sport.activites
    FOR EACH ROW WHEN (NEW.source = 'reel' AND NEW.date_debut > localtimestamp - interval '2 days')
    EXECUTE FUNCTION sport.creer_evenement();

-- Le déclencheur s'exécute avec les droits de celui qui insère : pipeline doit pouvoir écrire l'événement.
GRANT INSERT ON sport.evenements TO pipeline;

-- temps_reel : lit les événements et coche leurs dates, rien d'autre. Aucun accès au schéma rh.
CREATE ROLE temps_reel LOGIN PASSWORD :'mdp_temps_reel';
GRANT CONNECT ON DATABASE sport TO temps_reel;
GRANT USAGE ON SCHEMA sport TO temps_reel;
GRANT SELECT, UPDATE (publie_le, envoye_le) ON sport.evenements TO temps_reel;
