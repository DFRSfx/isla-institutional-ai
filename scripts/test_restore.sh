#!/bin/sh
set -eu

# Testa o restauro real do último backup PostgreSQL numa BD temporária
# dentro da rede Docker, verifica contagem de publicações e apaga a BD temporária.
LATEST_DUMP="$(ls -1t /backups/db/isla_ai_*.sql.gz 2>/dev/null | head -n 1 || true)"
if [ -z "$LATEST_DUMP" ]; then
  echo "[restore-test] ERRO: nenhum backup encontrado em /backups/db."
  exit 1
fi

TEST_DB="isla_ai_restore_test"
echo "[restore-test] A testar restauro de: $LATEST_DUMP"
gzip -t "$LATEST_DUMP"

PGPASSWORD="$POSTGRES_PASSWORD" psql -h db -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS ${TEST_DB};" \
  -c "CREATE DATABASE ${TEST_DB};"

gunzip -c "$LATEST_DUMP" | PGPASSWORD="$POSTGRES_PASSWORD" psql -h db -U "$POSTGRES_USER" -d "$TEST_DB" -v ON_ERROR_STOP=1 >/dev/null

PUB_COUNT="$(PGPASSWORD="$POSTGRES_PASSWORD" psql -h db -U "$POSTGRES_USER" -d "$TEST_DB" -tAc "SELECT COUNT(*) FROM publications WHERE is_active = true;")"
RES_COUNT="$(PGPASSWORD="$POSTGRES_PASSWORD" psql -h db -U "$POSTGRES_USER" -d "$TEST_DB" -tAc "SELECT COUNT(*) FROM researchers;")"

PGPASSWORD="$POSTGRES_PASSWORD" psql -h db -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS ${TEST_DB};" >/dev/null

echo "[restore-test] OK! Restauro verificado: publications=${PUB_COUNT}, researchers=${RES_COUNT}."
