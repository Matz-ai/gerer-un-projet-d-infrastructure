"""Écrit, page par page, les chiffres que le rapport Power BI doit afficher maintenant.

Mêmes vues et même rôle que Power BI, mais en SQL : si les deux donnent le même chiffre, le rapport est juste."""
import argparse
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sport.base import connexion

EURO, POURCENT, DECIMAL = "€", "%", "0,0"

# (page, [(titre dans le rapport, requête, format)]). Une requête à une valeur = une carte, sinon un tableau.
PAGES = [
    ("Coût des primes", [
        ("Taux de prime", "SELECT taux_applique FROM bi.historique_indicateurs WHERE dernier_calcul = 'oui'", POURCENT),
        ("Prime versée", """SELECT CASE WHEN count(*) = 0 THEN 0 ELSE sum(montant) END
                            FROM bi.cout_primes WHERE statut = 'Versée'""", EURO),
        ("Prime en attente", """SELECT CASE WHEN count(*) = 0 THEN 0 ELSE sum(montant) END
                                FROM bi.cout_primes WHERE statut = 'En attente'""", EURO),
        ("Salariés bénéficiaires", "SELECT coalesce(sum(nb_salaries), 0) FROM bi.cout_primes WHERE statut = 'Versée'", None),
        ("Trajets à vérifier", "SELECT coalesce(sum(nb_salaries), 0) FROM bi.cout_primes WHERE statut = 'En attente'", None),
        ("Dernier calcul", "SELECT max(calcule_le) FROM bi.historique_indicateurs", None),
        ("Coût par département", "SELECT departement, statut, montant FROM bi.cout_primes ORDER BY 2, 3 DESC", EURO),
        ("Bénéficiaires par département",
         "SELECT departement, nb_salaries FROM bi.cout_primes WHERE statut = 'Versée' ORDER BY 2 DESC, 1", None),
        ("Coût à chaque date de calcul (versée, en attente)",
         """SELECT date_reference, cout_primes_arrondi, cout_en_attente_arrondi
            FROM bi.historique_indicateurs ORDER BY 1""", EURO),
        ("Distance domicile-bureau", "SELECT tranche, mode, nb_salaries FROM bi.trajets ORDER BY ordre_tranche, mode", None),
    ]),
    ("Jours bien-être", [
        ("Jours accordés", "SELECT sum(jours_bien_etre) FROM bi.jours_bien_etre", None),
        ("Bénéficiaires", "SELECT count(*) FROM bi.jours_bien_etre WHERE jours_bien_etre > 0", None),
        ("Part des salariés", """SELECT count(*) FILTER (WHERE jours_bien_etre > 0)::numeric / nullif(count(*), 0)
                                 FROM bi.jours_bien_etre""", POURCENT),
        ("À 1 à 5 activités du seuil", "SELECT count(*) FROM bi.jours_bien_etre WHERE seances_manquantes BETWEEN 1 AND 5", None),
        ("Jours accordés par département",
         "SELECT departement, sum(jours_bien_etre) FROM bi.jours_bien_etre GROUP BY 1 ORDER BY 2 DESC, 1", None),
        ("Part des salariés qui y ont droit",
         """SELECT departement, count(*) FILTER (WHERE jours_bien_etre > 0)::numeric / count(*)
            FROM bi.jours_bien_etre GROUP BY 1 ORDER BY 2 DESC, 1""", POURCENT),
        ("Salariés par nombre d'activités",
         "SELECT tranche, count(*) FROM bi.jours_bien_etre GROUP BY tranche, ordre_tranche ORDER BY ordre_tranche", None),
    ]),
    ("Pratique sportive", [
        ("Activités", "SELECT count(*) FROM bi.pratique_sportive", None),
        ("Pratiquants", "SELECT count(DISTINCT id_salarie) FROM bi.pratique_sportive", None),
        ("Distance totale (km)", "SELECT round(sum(distance_km)) FROM bi.pratique_sportive", None),
        ("Heures de sport", "SELECT round(sum(duree_min) / 60) FROM bi.pratique_sportive", None),
        ("Saisies en direct", "SELECT count(*) FROM bi.pratique_sportive WHERE origine = 'Saisie en direct'", None),
        ("Activités par sport", "SELECT type_sport, count(*) FROM bi.pratique_sportive GROUP BY 1 ORDER BY 2 DESC, 1", None),
        ("Activités par mois", "SELECT mois, count(*) FROM bi.pratique_sportive GROUP BY 1 ORDER BY 1", None),
    ]),
    ("Surveillance", [
        ("Échecs sur 7 jours", """SELECT count(*) FROM bi.suivi_etapes
                                  WHERE etat IN ('Échouée', 'Interrompue') AND age_jours < 7""", None),
        ("Messages en attente", "SELECT attente_redpanda + attente_slack FROM bi.suivi_temps_reel", None),
        ("Messages rejetés sur 7 jours", "SELECT rejets_7j FROM bi.suivi_temps_reel", None),
        ("Délai moyen vers Slack (s)", "SELECT delai_moyen_7j_s FROM bi.suivi_temps_reel", DECIMAL),
        ("Dernier passage", "SELECT max(debut) FROM bi.suivi_etapes", None),
        ("Où en est chaque étape",
         "SELECT libelle, etat, resultat FROM bi.suivi_etapes WHERE dernier_passage = 'oui' ORDER BY 1", None),
        ("Étapes du pipeline par jour",
         """SELECT jour, etat, count(*) FROM bi.suivi_etapes WHERE flux = 'pipeline'
            GROUP BY 1, 2 ORDER BY 1 DESC, 2 LIMIT 10""", None),
    ]),
]


def ecrire_valeur(valeur, forme=None):
    """Écrit la valeur comme Power BI sur un Windows en français."""
    if valeur is None:
        return "(vide)"
    if isinstance(valeur, datetime):
        return f"{valeur:%d/%m/%Y %H:%M}"
    if isinstance(valeur, date):
        return f"{valeur:%d/%m/%Y}"
    if isinstance(valeur, str):
        return valeur
    if forme == POURCENT:
        valeur *= 100
    decimales = {EURO: 2, POURCENT: 1, DECIMAL: 1}.get(forme, 0)
    texte = f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return texte + (f" {forme}" if forme in (EURO, POURCENT) else "")


def rediger(conn, moment):
    lignes = ["# Chiffres attendus dans le rapport Power BI", "",
              f"Calculés le {moment:%d/%m/%Y à %H:%M} par `python -m sport.chiffres_attendus`, avec le rôle `powerbi`.", ""]
    for page, indicateurs in PAGES:
        cartes, tableaux = [], []
        for titre, requete, forme in indicateurs:
            resultat = conn.execute(requete).fetchall()
            if len(resultat) == 1 and len(resultat[0]) == 1:
                cartes.append(f"| {titre} | {ecrire_valeur(resultat[0][0], forme)} |")
            else:
                tableaux += [f"**{titre}**", ""] + [
                    # Le format ne vaut que pour les montants, pas pour les entiers ni les dates.
                    "- " + " · ".join(ecrire_valeur(v, forme if isinstance(v, Decimal) else None) for v in ligne)
                    for ligne in resultat] + ([] if resultat else ["- (aucune ligne)"]) + [""]
        lignes += [f"## {page}", "", "| Carte | Valeur |", "|---|---|", *cartes, "", *tableaux]
    return "\n".join(lignes).rstrip() + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sortie", type=Path, default=Path("powerbi/chiffres_du_jour.md"))
    sortie = parser.parse_args().sortie
    with connexion("powerbi") as conn:
        sortie.write_text(rediger(conn, datetime.now()), encoding="utf-8")
    print(f"Chiffres écrits dans {sortie}")
