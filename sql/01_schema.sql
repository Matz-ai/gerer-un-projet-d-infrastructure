-- Trois schémas = trois niveaux d'accès : rh (sensible), sport (activités), bi (vues pour Power BI).
CREATE SCHEMA rh;
CREATE SCHEMA sport;
CREATE SCHEMA bi;

CREATE TABLE rh.salaries (
    id_salarie           integer PRIMARY KEY,
    nom                  text NOT NULL,
    prenom               text NOT NULL,
    departement          text NOT NULL,
    salaire_brut_annuel  numeric(10, 2) NOT NULL CHECK (salaire_brut_annuel > 0),
    moyen_deplacement    text NOT NULL CHECK (moyen_deplacement IN ('marche', 'velo', 'transports', 'voiture')),
    -- Vide = distance pas encore connue (Google Maps la remplira au lot 2).
    distance_domicile_km numeric(6, 2) CHECK (distance_domicile_km >= 0),
    sport_declare        text,
    -- Distingue le jeu fictif des vrais fichiers, pour pouvoir le purger.
    source               text NOT NULL CHECK (source IN ('fictif', 'officiel'))
);

CREATE TABLE sport.activites (
    id_activite bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_salarie  integer NOT NULL REFERENCES rh.salaries,
    date_debut  timestamp NOT NULL,  -- heure locale (Paris)
    type_sport  text NOT NULL,
    distance_m  integer CHECK (distance_m >= 0),  -- vide si sans objet (escalade...)
    date_fin    timestamp NOT NULL,
    commentaire text,
    -- Relancer le simulateur ne doit remplacer que ses propres lignes.
    source      text NOT NULL DEFAULT 'reel' CHECK (source IN ('simulation', 'reel')),
    CHECK (date_fin > date_debut)
);
CREATE INDEX ON sport.activites (id_salarie, date_debut);

-- Règles métier en base : on change une valeur, on relance le calcul, sans toucher au code.
CREATE TABLE rh.parametres (
    cle         text PRIMARY KEY,
    valeur      numeric NOT NULL CHECK (valeur >= 0),
    description text NOT NULL
);
INSERT INTO rh.parametres VALUES
    ('taux_prime',             0.05, 'Part du salaire brut annuel versée en prime sportive'),
    ('seuil_activites',        15,   'Nombre minimal d''activités sur 12 mois'),
    ('jours_bien_etre',        5,    'Journées accordées quand le seuil est atteint'),
    ('distance_max_marche_km', 15,   'Trajet maximal plausible à pied ou en courant'),
    ('distance_max_velo_km',   25,   'Trajet maximal plausible à vélo, trottinette, autres');

CREATE TABLE rh.eligibilite (
    id_salarie      integer REFERENCES rh.salaries,
    date_reference  date,  -- dernier jour de la période de 12 mois
    statut_prime    text NOT NULL CHECK (statut_prime IN ('accordee', 'a_verifier', 'non_concerne')),
    taux_applique   numeric NOT NULL,  -- garde la trace du taux utilisé
    montant_prime   numeric(10, 2) NOT NULL,
    nb_activites    integer NOT NULL,
    jours_bien_etre integer NOT NULL,
    calcule_le      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_salarie, date_reference)  -- interdit les doublons
);

-- Vues Power BI : ni nom, ni salaire, ni commentaire libre, ni prime individuelle
-- (prime / taux = salaire). Seul le dernier calcul est montré, pour ne pas additionner deux dates.
CREATE VIEW bi.salaries AS
    SELECT id_salarie, departement, moyen_deplacement, sport_declare FROM rh.salaries;

CREATE VIEW bi.activites AS
    SELECT id_activite, id_salarie, date_debut, date_fin, type_sport, distance_m FROM sport.activites;

CREATE VIEW bi.eligibilite AS
    SELECT id_salarie, date_reference, statut_prime, nb_activites, jours_bien_etre
    FROM rh.eligibilite
    WHERE date_reference = (SELECT max(date_reference) FROM rh.eligibilite);

CREATE VIEW bi.cout_par_departement AS
    SELECT e.date_reference, s.departement,
           count(*) FILTER (WHERE e.statut_prime = 'accordee') AS nb_primes,
           sum(e.montant_prime)   AS cout_primes,
           sum(e.jours_bien_etre) AS jours_bien_etre
    FROM rh.eligibilite e JOIN rh.salaries s USING (id_salarie)
    WHERE e.date_reference = (SELECT max(date_reference) FROM rh.eligibilite)
    GROUP BY e.date_reference, s.departement;
