#!/usr/bin/env bash
set -euo pipefail

DUMP_FILE="${1:-}"
if [[ -z "$DUMP_FILE" || ! -f "$DUMP_FILE" ]]; then
  echo "Usage: $0 <path-to-backup-file>"
  exit 1
fi

if [[ "$DUMP_FILE" == *.dump ]]; then
  echo "Restoring PostgreSQL from ${DUMP_FILE}..."
  pg_restore --clean --if-exists --no-owner --no-acl -d "${PGDATABASE:-atom}" "$DUMP_FILE"
  echo "Restore complete."
else
  DEST="${SQLITE_PATH:-./backend/data/atom_dev.db}"
  echo "Restoring SQLite backup ${DUMP_FILE} -> ${DEST}..."
  cp "$DUMP_FILE" "$DEST"
  echo "Restore complete."
fi
