"""Tests de données Soda : vérifie les trois contrats de soda/. Un seul contrôle KO fait échouer la commande."""
import os
from pathlib import Path

# Avant l'import de Soda : aucune statistique d'usage envoyée à l'éditeur, ce sont des données RH.
os.environ["SODA_CORE_TELEMETRY_ENABLED"] = "false"
os.environ.setdefault("POSTGRES_HOST", "127.0.0.1")

from soda_core.contracts import verify_contract_locally  # noqa: E402

DOSSIER = Path(__file__).parent.parent / "soda"
CONTRATS = ("salaries", "activites", "eligibilite")


def verifier(contrat, **source):
    """Renvoie [(nom du contrôle, état)]. Les tests passent leur propre source, pour rester dans leur transaction."""
    source = source or {"data_source_file_path": str(DOSSIER / "base.yml")}
    session = verify_contract_locally(contract_file_path=str(DOSSIER / f"{contrat}.yml"), **source)
    resultats = [(c.check.name, c.outcome.value) for r in session.contract_verification_results for c in r.check_results]
    if session.has_errors or not resultats:
        raise RuntimeError(f"Soda n'a pas pu vérifier « {contrat} » : {session.get_errors_str()}")
    return resultats


def controler(**source):
    """Vérifie les trois contrats avant d'échouer : on voit tous les problèmes en une fois. Renvoie le nombre de contrôles."""
    ko, nb = [], 0
    for contrat in CONTRATS:
        for nom, etat in verifier(contrat, **source):
            nb += 1
            # Un contrôle non évalué compte comme KO : on n'a rien prouvé.
            print(f"  [{'OK' if etat == 'PASSED' else 'KO'}] {contrat} : {nom}")
            if etat != "PASSED":
                ko.append(f"{contrat} : {nom}")
    if ko:
        raise ValueError(f"{len(ko)} contrôle(s) de données KO : {' ; '.join(ko)}")
    return nb


if __name__ == "__main__":
    controler()
