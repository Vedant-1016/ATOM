#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

if [[ -n "${PGHOST:-}" || "${DATABASE_URL:-}" == postgresql* ]]; then
  OUT="${BACKUP_DIR}/atom_${TIMESTAMP}.dump"
  echo "Backing up PostgreSQL to ${OUT}..."
  pg_dump -Fc --no-owner --no-acl -f "$OUT"
  echo "Backup complete: ${OUT}"
else
  SRC="${SQLITE_PATH:-./backend/data/atom_dev.db}"
  OUT="${BACKUP_DIR}/atom_dev_${TIMESTAMP}.db"
  echo "Backing up SQLite ${SRC} to ${OUT}..."
  cp "$SRC" "$OUT"
  echo "Backup complete: ${OUT}"
fi
