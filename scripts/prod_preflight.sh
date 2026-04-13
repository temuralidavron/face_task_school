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

require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Kerakli buyruq topilmadi: $cmd" >&2
    exit 1
  fi
}

if [[ ! -f .env ]]; then
  echo ".env topilmadi. Avval .env.example dan .env yarating." >&2
  exit 1
fi

require_command docker

if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose plugin topilmadi. 'docker compose version' ishlashi kerak." >&2
  exit 1
fi

APP_DOMAIN="$(env_value APP_DOMAIN)"
ACME_EMAIL="$(env_value ACME_EMAIL)"
POSTGRES_PASSWORD="$(env_value POSTGRES_PASSWORD)"
SECRET_KEY="$(env_value SECRET_KEY)"

if [[ -z "$APP_DOMAIN" || "$APP_DOMAIN" == "example.com" ]]; then
  echo "APP_DOMAIN hali production qiymatga almashtirilmagan." >&2
  exit 1
fi

if [[ -z "$ACME_EMAIL" || "$ACME_EMAIL" == "admin@example.com" ]]; then
  echo "ACME_EMAIL hali production qiymatga almashtirilmagan." >&2
  exit 1
fi

if [[ -z "$SECRET_KEY" || "$SECRET_KEY" == "replace-with-a-long-random-string" ]]; then
  echo "SECRET_KEY hali almashtirilmagan." >&2
  exit 1
fi

if [[ -z "$POSTGRES_PASSWORD" || "$POSTGRES_PASSWORD" == "change-me" ]]; then
  echo "POSTGRES_PASSWORD hali almashtirilmagan." >&2
  exit 1
fi

mkdir -p media .runtime_worker_previews .runtime_logs

if [[ -f backup.sql ]]; then
  echo "backup.sql topildi: $ROOT_DIR/backup.sql"
else
  echo "Ogohlantirish: backup.sql topilmadi. Restore qilmoqchi bo'lsangiz faylni shu yerga tashlang." >&2
fi

if [[ -d "10-sinflar (extract.me)" ]]; then
  echo "10-sinflar dataset topildi."
else
  echo "Ogohlantirish: 10-sinflar dataset topilmadi." >&2
fi

if [[ -d "11 sinf (extract.me)" ]]; then
  echo "11-sinflar dataset topildi."
else
  echo "Ogohlantirish: 11-sinflar dataset topilmadi." >&2
fi

if [[ -f "ml_models/face_detection_yunet_2023mar.onnx" ]]; then
  echo "YuNet detector modeli topildi."
else
  echo "face_detection_yunet_2023mar.onnx topilmadi. Attendance ishga tushmaydi." >&2
  exit 1
fi

if [[ -f "ml_models/w600k_r50.onnx" ]]; then
  echo "ArcFace modeli topildi."
else
  echo "Ogohlantirish: ml_models/w600k_r50.onnx topilmadi. ArcFace recognition ishlashi uchun bu faylni serverga alohida ko'chiring." >&2
fi

docker compose config >/dev/null

echo
echo "Preflight muvaffaqiyatli o'tdi."
echo "Domain: $APP_DOMAIN"
echo "SSL email: $ACME_EMAIL"
echo "Keyingi qadam: scripts/prod_up.sh"
