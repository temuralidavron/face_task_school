#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

SQL_FILE="${1:-backup.sql}"
TRUNCATE_FLAG="${2:---truncate}"

if [[ "$SQL_FILE" != /* ]]; then
  SQL_FILE="$ROOT_DIR/$SQL_FILE"
fi

if [[ ! -f "$SQL_FILE" ]]; then
  echo "SQL fayl topilmadi: $SQL_FILE" >&2
  exit 1
fi

if [[ "$TRUNCATE_FLAG" != "--truncate" && "$TRUNCATE_FLAG" != "--no-truncate" ]]; then
  echo "Ikkinchi parametr faqat --truncate yoki --no-truncate bo'lishi mumkin." >&2
  exit 1
fi

IMPORT_ARGS=(manage import_backup_sql /tmp/backup.sql)
if [[ "$TRUNCATE_FLAG" == "--truncate" ]]; then
  IMPORT_ARGS+=(--truncate)
fi

docker compose run --rm \
  -v "$SQL_FILE:/tmp/backup.sql:ro" \
  web "${IMPORT_ARGS[@]}"

echo
echo "Backup import tugadi."
echo "Keyingi qadam: scripts/prod_prepare_arcface.sh sync-missing"
