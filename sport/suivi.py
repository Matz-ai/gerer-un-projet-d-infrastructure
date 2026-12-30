"""Suivi : une ligne par tentative d'étape dans suivi.etapes (début, fin, état, lignes traitées)."""
from contextlib import contextmanager
from types import SimpleNamespace

from sport.base import connexion


def resume(erreur):
    """Première ligne seulement : la suite d'une erreur PostgreSQL peut citer la ligne fautive, salaire compris."""
    return f"{type(erreur).__name__} : {(str(erreur).splitlines() or [''])[0][:300]}"


@contextmanager
def suivre(etape, flux="manuel", execution=None):
    """Connexion à part, validée aussitôt : l'échec reste écrit même si le travail de l'étape est annulé."""
    with connexion() as journal:
        journal.autocommit = True
        numero = journal.execute(
            "INSERT INTO suivi.etapes (flux, execution, etape) VALUES (%s, %s, %s) RETURNING id",
            (flux, execution, etape),
        ).fetchone()[0]
        fin = "UPDATE suivi.etapes SET fin = clock_timestamp(), etat = %s, lignes = %s, message = %s WHERE id = %s"
        mesure = SimpleNamespace(lignes=None)
        try:
            yield mesure
        except Exception as erreur:
            journal.execute(fin, ("echouee", mesure.lignes, resume(erreur), numero))
            raise
        journal.execute(fin, ("reussie", mesure.lignes, None, numero))
