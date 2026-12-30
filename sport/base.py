"""Connexion à PostgreSQL, partagée par tous les scripts."""
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()


def connexion(role="pipeline"):
    """Se connecte avec le rôle limité par défaut ; « admin » ne sert qu'aux tests."""
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "127.0.0.1"),  # « postgres » depuis un conteneur
        port=os.environ.get("POSTGRES_PORT", "5433"),
        dbname="sport",
        user=role,
        password=os.environ[f"{role.upper()}_PASSWORD"],
    )
