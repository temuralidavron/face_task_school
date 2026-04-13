#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

mkdir -p media .runtime_worker_previews .runtime_logs

docker compose up -d --build --remove-orphans db web nginx
docker compose ps

APP_DOMAIN_LINE="$(grep -E '^APP_DOMAIN=' .env 2>/dev/null | tail -n 1 || true)"
APP_DOMAIN="${APP_DOMAIN_LINE#*=}"
APP_DOMAIN="${APP_DOMAIN%\"}"
APP_DOMAIN="${APP_DOMAIN#\"}"

echo
echo "Core servislar ishga tushdi."
echo "Local health: http://127.0.0.1:8000/health/"
if [[ -n "$APP_DOMAIN" ]]; then
  echo "HTTP URL: http://$APP_DOMAIN"
  echo "HTTPS olish: ./scripts/prod_issue_cert.sh"
fi
echo "Workerlar alohida ishga tushadi: scripts/prod_start_workers.sh"
