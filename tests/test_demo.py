"""Préparation de la démo : seules les variables obligatoires du .env bloquent."""
import pytest

from sport import demo

EXEMPLE = "PIPELINE_PASSWORD=a_remplacer\nKESTRA_PORT=8085\nDOSSIER_DONNEES=\n"


@pytest.mark.parametrize("env, manquante", [
    ("PIPELINE_PASSWORD=secret\nKESTRA_PORT=8085\n", None),  # variable facultative absente : accepté
    ("PIPELINE_PASSWORD=a_remplacer\nKESTRA_PORT=8085\n", "PIPELINE_PASSWORD"),
    ("PIPELINE_PASSWORD=secret\n", "KESTRA_PORT"),
])
def test_variables_obligatoires(tmp_path, monkeypatch, env, manquante):
    (tmp_path / ".env.example").write_text(EXEMPLE, encoding="utf-8")
    (tmp_path / ".env").write_text(env, encoding="utf-8")
    monkeypatch.setattr(demo, "RACINE", tmp_path)
    if manquante is None:
        demo.verifier_env()
    else:
        with pytest.raises(ValueError, match=manquante):
            demo.verifier_env()
