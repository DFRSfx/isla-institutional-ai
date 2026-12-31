#!/bin/sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-86400}"
BACKUP_ON_START="${BACKUP_ON_START:-true}"

mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/reports"

run_backup() {
  TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
  DB_FILE="$BACKUP_DIR/db/isla_ai_${TIMESTAMP}.sql.gz"
  REPORTS_FILE="$BACKUP_DIR/reports/reports_${TIMESTAMP}.tar.gz"

  echo "[backup] ${TIMESTAMP} — a iniciar backup PostgreSQL..."
  PGPASSWORD="$POSTGRES_PASSWORD" pg_dump \
    -h db \
    -U "$POSTGRES_USER" \
    -d "$POSTGRES_DB" \
    --no-owner \
    --no-privileges \
    | gzip -9 > "$DB_FILE"

  gzip -t "$DB_FILE"
  echo "[backup] PostgreSQL OK: $DB_FILE ($(du -h "$DB_FILE" | cut -f1))"

  if [ -d /reports_output ]; then
    tar -czf "$REPORTS_FILE" -C /reports_output .
    gzip -t "$REPORTS_FILE"
    echo "[backup] Reports OK: $REPORTS_FILE ($(du -h "$REPORTS_FILE" | cut -f1))"
  fi

  find "$BACKUP_DIR/db" -type f -name "*.sql.gz" -mtime +"$RETENTION_DAYS" -delete
  find "$BACKUP_DIR/reports" -type f -name "*.tar.gz" -mtime +"$RETENTION_DAYS" -delete
  echo "[backup] Limpeza concluída (retenção: ${RETENTION_DAYS} dias)."
}

if [ "$BACKUP_ON_START" = "true" ]; then
  run_backup
fi

while true; do
  sleep "$INTERVAL_SECONDS"
  run_backup
done
