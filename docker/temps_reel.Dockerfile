# Relais et notifieur : une même image, deux commandes (voir docker-compose.yml).
FROM python:3.12-slim
WORKDIR /app
# PYTHONUNBUFFERED : les logs apparaissent tout de suite dans « docker compose logs ».
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
# Sans Soda ni pytest, inutiles ici.
RUN grep -E "^(confluent-kafka|psycopg|python-dotenv)" requirements.txt > flux.txt && pip install --no-cache-dir -r flux.txt
USER nobody
