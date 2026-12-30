# Kestra avec Python et nos dépendances : les étapes tournent dans ce conteneur, sans lui donner accès à Docker.
FROM kestra/kestra:v2.0.17-slim

USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv tzdata && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
# /app/.venv/bin est déjà dans le PATH de l'image Kestra : « python » désigne donc cet environnement.
RUN python3 -m venv /app/.venv && /app/.venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt
# Seul plugin utile : lancer une commande.
RUN /app/kestra plugins install io.kestra.plugin:plugin-script-shell:2.0.0 && chown -R kestra:kestra /app/plugins
# Dossier de la base interne de Kestra : créé ici pour que le volume appartienne à l'utilisateur kestra.
RUN mkdir -p /app/donnees && chown kestra:kestra /app/donnees
USER kestra
