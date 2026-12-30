-- Lot 5 : les vues lues par le rapport Power BI. Peut être rejoué sur une base déjà remplie.
-- Ni nom, ni adresse, ni salaire, ni prime individuelle. Heures de Paris sans fuseau : Power BI les lit telles quelles.

-- En dessous de cet effectif, un montant de prime n'est jamais montré seul (prime / taux = salaire).
INSERT INTO rh.parametres VALUES
    ('effectif_minimal', 5, 'Nombre minimal de salariés derrière un montant montré dans le rapport')
ON CONFLICT (cle) DO NOTHING;

-- Le détail exact par date reste dans rh, pour le recalcul. Le rapport lit la version arrondie, plus bas.
CREATE OR REPLACE VIEW rh.historique_indicateurs AS
    SELECT date_reference, max(taux_applique) AS taux_applique, count(*) AS nb_salaries,
           count(*) FILTER (WHERE statut_prime = 'accordee')   AS nb_primes,
           sum(montant_prime)                                  AS cout_primes,
           count(*) FILTER (WHERE statut_prime = 'a_verifier') AS nb_a_verifier,
           sum(montant_en_attente)                             AS cout_en_attente,
           sum(jours_bien_etre)                                AS jours_bien_etre,
           max(calcule_le)                                     AS calcule_le
    FROM rh.eligibilite GROUP BY date_reference;
GRANT SELECT ON rh.historique_indicateurs TO pipeline;

-- Les anciennes vues donnaient le montant exact d'un petit département, ou plus de détail que le rapport n'en demande.
DROP VIEW IF EXISTS bi.cout_par_departement, bi.salaries, bi.activites, bi.eligibilite,
    bi.cout_primes, bi.historique_indicateurs, bi.ecarts_trajet, bi.jours_bien_etre, bi.pratique_sportive,
    bi.departements, bi.suivi_etapes, bi.suivi_temps_reel, bi.trajets;

CREATE VIEW bi.departements AS
    SELECT DISTINCT departement FROM rh.salaries;

-- Coût du dernier calcul. Les petits groupes sont fusionnés, pas masqués : la somme des lignes reste le vrai total,
-- et « total - lignes visibles » ne redonne que la ligne fusionnée, qui couvre au moins effectif_minimal salariés.
CREATE VIEW bi.cout_primes AS
    WITH seuil AS (
        -- Paramètre effacé par erreur : on garde 5, plutôt que de tout montrer.
        SELECT coalesce((SELECT valeur FROM rh.parametres WHERE cle = 'effectif_minimal'), 5) AS mini
    ),
    groupes AS (
        SELECT e.date_reference, v.statut, s.departement, count(*) AS nb, sum(v.montant) AS montant
        FROM rh.eligibilite e
        JOIN rh.salaries s USING (id_salarie)
        CROSS JOIN LATERAL (VALUES ('Versée',     'accordee',   e.montant_prime),
                                   ('En attente', 'a_verifier', e.montant_en_attente)) v (statut, code, montant)
        WHERE v.code = e.statut_prime
          AND e.date_reference = (SELECT max(date_reference) FROM rh.eligibilite)
        GROUP BY e.date_reference, v.statut, s.departement
    ),
    cumuls AS (  -- du plus petit groupe au plus grand : combien de salariés avant celui-ci ?
        SELECT *, coalesce(sum(nb) OVER (PARTITION BY statut ORDER BY nb, departement
                                         ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS avant
        FROM groupes
    ),
    libelles AS (
        -- Un groupe est fusionné s'il est petit, ou s'il manque encore du monde dans la ligne fusionnée.
        SELECT date_reference, statut, nb, montant, mini,
               CASE WHEN nb < mini OR (avant > 0 AND avant < mini)
                    THEN 'Départements regroupés' ELSE departement END AS departement
        FROM cumuls CROSS JOIN seuil
    )
    SELECT date_reference, statut, departement, sum(nb)::integer AS nb_salaries,
           -- Trop peu de salariés dans toute l'entreprise : plus rien à regrouper, le montant reste vide.
           CASE WHEN sum(nb) >= max(mini) THEN sum(montant) END AS montant
    FROM libelles GROUP BY date_reference, statut, departement;

-- Arrondi au millier : d'une date à l'autre, un seul salarié peut avoir changé de statut,
-- et la différence de deux totaux exacts donnerait sa prime.
CREATE VIEW bi.historique_indicateurs AS
    WITH seuil AS (SELECT coalesce((SELECT valeur FROM rh.parametres WHERE cle = 'effectif_minimal'), 5) AS mini)
    SELECT date_reference,
           CASE WHEN date_reference = max(date_reference) OVER () THEN 'oui' ELSE 'non' END AS dernier_calcul,
           taux_applique, nb_salaries, nb_primes,
           CASE WHEN nb_primes = 0 OR nb_primes >= mini
                THEN round(cout_primes, -3) END     AS cout_primes_arrondi,
           nb_a_verifier,
           CASE WHEN nb_a_verifier = 0 OR nb_a_verifier >= mini
                THEN round(cout_en_attente, -3) END AS cout_en_attente_arrondi,
           jours_bien_etre, calcule_le AT TIME ZONE 'Europe/Paris' AS calcule_le
    FROM rh.historique_indicateurs CROSS JOIN seuil;

-- L'identifiant suffit aux RH pour retrouver la personne dans rh.ecarts_trajet.
CREATE VIEW bi.ecarts_trajet AS
    SELECT e.id_salarie, s.departement, CASE e.moyen_deplacement WHEN 'marche' THEN 'Marche' ELSE 'Vélo' END AS mode,
           e.distance_domicile_km AS distance_km, e.distance_max_km, e.motif
    FROM rh.ecarts_trajet e JOIN rh.salaries s USING (id_salarie);

-- Répartition des trajets à pied ou à vélo : des effectifs seulement, ni identifiant ni département.
CREATE VIEW bi.trajets AS
    SELECT CASE s.moyen_deplacement WHEN 'marche' THEN 'Marche' ELSE 'Vélo' END AS mode, t.tranche, t.ordre_tranche,
           count(*)::integer AS nb_salaries
    FROM rh.salaries s
    CROSS JOIN LATERAL (SELECT width_bucket(s.distance_domicile_km, ARRAY[0, 2, 5, 10, 15, 25.01]) AS n) b
    CROSS JOIN LATERAL (SELECT coalesce((ARRAY['Moins de 2 km', '2 à 5 km', '5 à 10 km', '10 à 15 km', '15 à 25 km',
                                               'Plus de 25 km'])[b.n], 'Inconnue') AS tranche,
                               coalesce(b.n, 7) AS ordre_tranche) t
    WHERE s.moyen_deplacement IN ('marche', 'velo')
    GROUP BY 1, 2, 3;

-- Une ligne par salarié au dernier calcul, sans identifiant : le rapport compte, il ne désigne personne.
CREATE VIEW bi.jours_bien_etre AS
    SELECT s.departement, e.nb_activites, e.jours_bien_etre,
           greatest(p.valeur - e.nb_activites, 0)::integer AS seances_manquantes,
           CASE WHEN e.nb_activites = 0  THEN 'Aucune'
                WHEN e.nb_activites < 5  THEN '1 à 4'
                WHEN e.nb_activites < 10 THEN '5 à 9'
                WHEN e.nb_activites < 15 THEN '10 à 14'
                WHEN e.nb_activites < 30 THEN '15 à 29'
                WHEN e.nb_activites < 60 THEN '30 à 59'
                ELSE '60 et plus' END AS tranche,
           -- Sert à trier les tranches : par ordre alphabétique, « 10 à 14 » passerait avant « 5 à 9 ».
           width_bucket(e.nb_activites, ARRAY[1, 5, 10, 15, 30, 60]) AS ordre_tranche
    FROM rh.eligibilite e
    JOIN rh.salaries s USING (id_salarie)
    JOIN rh.parametres p ON p.cle = 'seuil_activites'
    WHERE e.date_reference = (SELECT max(date_reference) FROM rh.eligibilite);

-- Même fenêtre de 12 mois que le calcul, mais sans borne haute : une course saisie à l'instant apparaît aussitôt.
CREATE VIEW bi.pratique_sportive AS
    SELECT a.id_activite, a.id_salarie, s.departement, a.date_debut, to_char(a.date_debut, 'YYYY-MM') AS mois,
           a.type_sport, a.distance_m / 1000.0 AS distance_km,
           round(extract(epoch FROM a.date_fin - a.date_debut) / 60) AS duree_min,
           CASE a.source WHEN 'reel' THEN 'Saisie en direct' ELSE 'Simulation' END AS origine
    FROM sport.activites a JOIN rh.salaries s USING (id_salarie)
    WHERE a.date_debut >= (SELECT max(date_reference) FROM rh.eligibilite) - interval '1 year' + interval '1 day';

CREATE VIEW bi.suivi_etapes AS
    SELECT id, flux, execution, etape,
           debut AT TIME ZONE 'Europe/Paris' AS debut, fin AT TIME ZONE 'Europe/Paris' AS fin,
           (debut AT TIME ZONE 'Europe/Paris')::date AS jour,
           floor(extract(epoch FROM now() - debut) / 86400)::integer AS age_jours,
           -- Un conteneur tué ne peut pas écrire son échec : sans fin au bout d'une heure, on le dit.
           CASE WHEN etat = 'reussie' THEN 'Réussie' WHEN etat = 'echouee' THEN 'Échouée'
                WHEN debut < now() - interval '1 hour' THEN 'Interrompue' ELSE 'En cours' END AS etat,
           lignes, round(extract(epoch FROM fin - debut), 1) AS duree_s,
           CASE etape WHEN 'charger'  THEN '1. Charger les fichiers' WHEN 'trajets'   THEN '2. Mesurer les trajets'
                      WHEN 'calculer' THEN '3. Calculer les droits'  WHEN 'controler' THEN '4. Contrôler les données'
                      ELSE 'Surveiller le temps réel' END AS libelle,
           -- Le message d'une erreur technique peut citer une donnée RH : on ne montre que ceux de nos propres contrôles.
           CASE WHEN etat = 'echouee' AND etape IN ('controler', 'surveiller') AND message LIKE 'ValueError : %'
                    THEN regexp_replace(regexp_replace(message, '^ValueError : (\d+ contrôle\(s\) de données KO : )?', 'Règle non respectée : '),
                                        '(salaries|activites|eligibilite) : ', '', 'g')
                WHEN etat = 'echouee'   THEN 'Erreur technique, détail dans Kestra'
                WHEN etat <> 'reussie'  THEN NULL
                WHEN etape = 'charger'  THEN lignes || ' salariés lus'
                WHEN etape = 'trajets'  THEN CASE lignes WHEN 0 THEN 'Rien de nouveau à mesurer' ELSE lignes || ' mesurés' END
                WHEN etape = 'calculer' THEN lignes || ' résultats'
                WHEN etape = 'controler' THEN lignes || ' contrôles passés'
                WHEN lignes = 0          THEN 'Aucun message en attente'
                ELSE lignes || ' en attente' END AS resultat,
           CASE WHEN id = max(id) OVER (PARTITION BY flux, etape) THEN 'oui' ELSE 'non' END AS dernier_passage
    FROM suivi.etapes;

CREATE VIEW bi.suivi_temps_reel AS
    SELECT count(*) FILTER (WHERE publie_le IS NULL AND envoye_le IS NULL)     AS attente_redpanda,
           count(*) FILTER (WHERE publie_le IS NOT NULL AND envoye_le IS NULL) AS attente_slack,
           coalesce(round(extract(epoch FROM now() - min(cree_le) FILTER (WHERE envoye_le IS NULL))), 0)
                                                                               AS plus_ancienne_attente_s,
           round(avg(extract(epoch FROM envoye_le - cree_le)) FILTER (WHERE cree_le > now() - interval '7 days'), 1)
                                                                               AS delai_moyen_7j_s,
           round(max(extract(epoch FROM envoye_le - cree_le)) FILTER (WHERE cree_le > now() - interval '7 days'), 1)
                                                                               AS delai_max_7j_s,
           max(envoye_le) AT TIME ZONE 'Europe/Paris'                          AS dernier_envoi,
           (SELECT count(*) FROM suivi.rejets WHERE recu_le > now() - interval '7 days') AS rejets_7j
    FROM sport.evenements;

-- Supprimer une vue efface aussi ses droits.
GRANT SELECT ON ALL TABLES IN SCHEMA bi TO powerbi;
GRANT SELECT ON bi.suivi_temps_reel TO pipeline;
