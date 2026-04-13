#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

docker compose run --rm certbot renew --webroot -w /var/www/certbot
docker compose restart nginx

echo
echo "Sertifikat yangilandi va nginx qayta yuklandi."
