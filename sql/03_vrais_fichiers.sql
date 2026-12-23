-- Lot 2 : vrais fichiers RH et contrôle des trajets.
-- Écrit pour pouvoir être rejoué sur une base du lot 1 déjà remplie (IF NOT EXISTS, OR REPLACE).

-- L'adresse sert uniquement à calculer la distance domicile-bureau ; elle reste dans le schéma rh.
ALTER TABLE rh.salaries ADD COLUMN IF NOT EXISTS adresse text;

-- Le fichier RH fait foi : un salarié qui n'y est plus (ou un salarié fictif) doit pouvoir être retiré.
GRANT DELETE ON rh.salaries TO pipeline;

-- Ce que les contrôles du chargement ont trouvé, remplacé à chaque chargement.
CREATE TABLE IF NOT EXISTS rh.anomalies_chargement (
    fichier    text NOT NULL,
    ligne      integer,          -- numéro de ligne dans Excel, pour retrouver la case
    id_salarie integer,
    gravite    text NOT NULL CHECK (gravite IN ('bloquante', 'avertissement')),
    message    text NOT NULL,
    detectee_le timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT, INSERT, DELETE ON rh.anomalies_chargement TO pipeline;

-- Cache des distances Google Maps : une adresse et un mode déjà calculés ne sont jamais repayés.
-- Clé sur l'adresse et non sur le salarié : si l'adresse change, la distance est recalculée.
CREATE TABLE IF NOT EXISTS rh.distances_trajet (
    adresse     text NOT NULL,
    destination text NOT NULL,
    mode        text NOT NULL CHECK (mode IN ('marche', 'velo')),
    distance_km numeric(6, 2) CHECK (distance_km >= 0),  -- vide : Google n'a pas trouvé d'itinéraire
    calculee_le timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (adresse, destination, mode)
);
GRANT SELECT, INSERT ON rh.distances_trajet TO pipeline;

-- Liste des écarts à faire remonter aux RH. Les seuils sont lus dans rh.parametres, comme pour le calcul.
CREATE OR REPLACE VIEW rh.ecarts_trajet AS
    WITH seuils AS (
        SELECT s.*, CASE s.moyen_deplacement
                        WHEN 'marche' THEN (SELECT valeur FROM rh.parametres WHERE cle = 'distance_max_marche_km')
                        WHEN 'velo'   THEN (SELECT valeur FROM rh.parametres WHERE cle = 'distance_max_velo_km')
                    END AS distance_max_km
        FROM rh.salaries s
        WHERE s.moyen_deplacement IN ('marche', 'velo')
    )
    SELECT id_salarie, nom, prenom, moyen_deplacement, distance_domicile_km, distance_max_km,
           CASE WHEN distance_domicile_km IS NULL THEN 'distance inconnue, à vérifier'
                ELSE 'trajet trop long pour ce mode' END AS motif
    FROM seuils
    WHERE distance_domicile_km IS NULL OR distance_domicile_km > distance_max_km;
GRANT SELECT ON rh.ecarts_trajet TO pipeline;
