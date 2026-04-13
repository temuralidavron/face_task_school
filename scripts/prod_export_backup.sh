#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

OUTPUT_FILE="${1:-backup.sql}"

env_value() {
  local key="$1"
  local line
  line="$(grep -E "^${key}=" .env 2>/dev/null | tail -n 1 || true)"
  printf '%s' "${line#*=}" | sed "s/^['\"]//; s/['\"]$//"
}

POSTGRES_DB="${POSTGRES_DB:-$(env_value POSTGRES_DB)}"
POSTGRES_USER="${POSTGRES_USER:-$(env_value POSTGRES_USER)}"

if [[ -z "$POSTGRES_DB" || -z "$POSTGRES_USER" ]]; then
  echo "POSTGRES_DB yoki POSTGRES_USER aniqlanmadi. .env ni tekshiring." >&2
  exit 1
fi

if [[ "$OUTPUT_FILE" != /* ]]; then
  OUTPUT_FILE="$ROOT_DIR/$OUTPUT_FILE"
fi

mkdir -p "$(dirname "$OUTPUT_FILE")"

docker compose exec -T db pg_dump \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" > "$OUTPUT_FILE"

echo
echo "Backup export tugadi: $OUTPUT_FILE"
echo "Serverga shu faylni olib o'tib restore qilishingiz mumkin."
