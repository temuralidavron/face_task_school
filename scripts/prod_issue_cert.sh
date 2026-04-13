#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

env_value() {
  local key="$1"
  local line
  line="$(grep -E "^${key}=" .env 2>/dev/null | tail -n 1 || true)"
  printf '%s' "${line#*=}" | sed "s/^['\"]//; s/['\"]$//"
}

APP_DOMAIN="${1:-$(env_value APP_DOMAIN)}"
ACME_EMAIL="${2:-$(env_value ACME_EMAIL)}"

if [[ -z "$APP_DOMAIN" || "$APP_DOMAIN" == "example.com" ]]; then
  echo "APP_DOMAIN hali production qiymatga almashtirilmagan." >&2
  exit 1
fi

if [[ -z "$ACME_EMAIL" || "$ACME_EMAIL" == "admin@example.com" ]]; then
  echo "ACME_EMAIL hali production qiymatga almashtirilmagan." >&2
  exit 1
fi

docker compose up -d db web nginx

docker compose run --rm certbot certonly \
  --webroot \
  -w /var/www/certbot \
  -d "$APP_DOMAIN" \
  --email "$ACME_EMAIL" \
  --agree-tos \
  --no-eff-email

docker compose restart nginx
docker compose ps nginx

echo
echo "HTTPS sertifikat olindi: https://$APP_DOMAIN"
