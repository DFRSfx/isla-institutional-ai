#!/bin/sh
set -eu

# Deploy reproduzível: migrações Alembic controladas + build + arranque + smoke test
echo "[deploy] 1/4 A validar docker-compose.yml..."
docker compose config --quiet

echo "[deploy] 2/4 A construir e iniciar serviços..."
docker compose up -d --build

echo "[deploy] 3/4 A garantir migrações Alembic atualizadas..."
docker compose exec -T backend alembic upgrade head

echo "[deploy] 4/4 Smoke check via Nginx..."
HTTP_PORT="${NGINX_HTTP_PORT:-5173}"
curl -fsS "http://127.0.0.1:${HTTP_PORT}/health"
echo ""
echo "[deploy] Concluído com sucesso."
