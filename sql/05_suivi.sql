-- Lot 4 : suivi des exécutions, état du temps réel, historique des indicateurs.
-- Peut être rejoué sur une base déjà remplie : rien n'est supprimé.
CREATE SCHEMA IF NOT EXISTS suivi;

-- Une ligne par tentative d'étape : une relance automatique laisse donc une trace de l'échec précédent.
CREATE TABLE IF NOT EXISTS suivi.etapes (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flux      text NOT NULL,             -- pipeline, surveillance ou manuel
    execution text,                      -- identifiant Kestra, pour retrouver les logs
    etape     text NOT NULL,
    debut     timestamptz NOT NULL DEFAULT now(),
    fin       timestamptz,
    etat      text NOT NULL DEFAULT 'en_cours' CHECK (etat IN ('en_cours', 'reussie', 'echouee')),
    lignes    integer,                   -- volumétrie : lignes traitées par l'étape
    message   text                       -- cause de l'échec, réservée à l'administration
);
CREATE INDEX IF NOT EXISTS etapes_etape_debut ON suivi.etapes (etape, debut);

-- Le message rejeté reste dans Redpanda (il peut contenir un nom) : ici, seulement la date et la raison.
CREATE TABLE IF NOT EXISTS suivi.rejets (
    recu_le timestamptz NOT NULL DEFAULT now(),
    raison  text NOT NULL
);

-- Prime qui serait due si les RH validaient le trajet. Gardée avec le résultat, comme le taux.
ALTER TABLE rh.eligibilite ADD COLUMN IF NOT EXISTS montant_en_attente numeric(10, 2) NOT NULL DEFAULT 0;

-- Vues Power BI. Le message d'erreur n'y est pas : il pourrait citer une donnée RH.
CREATE OR REPLACE VIEW bi.suivi_etapes AS
    SELECT id, flux, execution, etape, debut, fin,
           -- Un conteneur tué ne peut pas écrire son échec : sans fin au bout d'une heure, on le dit.
           CASE WHEN etat = 'en_cours' AND debut < now() - interval '1 hour' THEN 'interrompue' ELSE etat END AS etat,
           lignes, round(extract(epoch FROM fin - debut), 1) AS duree_s
    FROM suivi.etapes;

CREATE OR REPLACE VIEW bi.suivi_temps_reel AS
    SELECT count(*) FILTER (WHERE publie_le IS NULL AND envoye_le IS NULL)     AS attente_redpanda,
           count(*) FILTER (WHERE publie_le IS NOT NULL AND envoye_le IS NULL) AS attente_slack,
           coalesce(round(extract(epoch FROM now() - min(cree_le) FILTER (WHERE envoye_le IS NULL))), 0)
                                                                               AS plus_ancienne_attente_s,
           round(avg(extract(epoch FROM envoye_le - cree_le)) FILTER (WHERE cree_le > now() - interval '7 days'), 1)
                                                                               AS delai_moyen_7j_s,
           round(max(extract(epoch FROM envoye_le - cree_le)) FILTER (WHERE cree_le > now() - interval '7 days'), 1)
                                                                               AS delai_max_7j_s,
           max(envoye_le)                                                      AS dernier_envoi,
           (SELECT count(*) FROM suivi.rejets WHERE recu_le > now() - interval '7 days') AS rejets_7j
    FROM sport.evenements;

-- Totaux de l'entreprise par date de calcul : c'est ce que le recalcul met à jour.
CREATE OR REPLACE VIEW bi.historique_indicateurs AS
    SELECT date_reference, max(taux_applique) AS taux_applique, count(*) AS nb_salaries,
           count(*) FILTER (WHERE statut_prime = 'accordee')   AS nb_primes,
           sum(montant_prime)                                  AS cout_primes,
           count(*) FILTER (WHERE statut_prime = 'a_verifier') AS nb_a_verifier,
           sum(montant_en_attente)                             AS cout_en_attente,
           sum(jours_bien_etre)                                AS jours_bien_etre,
           max(calcule_le)                                     AS calcule_le
    FROM rh.eligibilite GROUP BY date_reference;

GRANT USAGE ON SCHEMA suivi TO pipeline, temps_reel;
GRANT SELECT, INSERT, UPDATE ON suivi.etapes TO pipeline;
GRANT SELECT ON suivi.rejets TO pipeline;
GRANT INSERT ON suivi.rejets TO temps_reel;
GRANT USAGE ON SCHEMA bi TO pipeline;
GRANT SELECT ON bi.suivi_temps_reel, bi.historique_indicateurs TO pipeline;
GRANT SELECT ON bi.suivi_etapes, bi.suivi_temps_reel, bi.historique_indicateurs TO powerbi;
