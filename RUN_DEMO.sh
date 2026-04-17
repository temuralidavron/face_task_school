#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

env_value() {
  local key="$1"
  local line
  line="$(grep -E "^${key}=" .env 2>/dev/null | tail -n 1 || true)"
  printf '%s' "${line#*=}" | sed "s/^['\"]//; s/['\"]$//"
}

set_env_value() {
  local key="$1"
  local value="$2"
  if grep -qE "^${key}=" .env; then
    perl -0pi -e "s/^${key}=.*\$/${key}=${value}/m" .env
  else
    printf '\n%s=%s\n' "$key" "$value" >> .env
  fi
}

require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Kerakli buyruq topilmadi: $cmd" >&2
    exit 1
  fi
}

wait_for_health() {
  local url="$1"
  local timeout_seconds="${2:-180}"
  local deadline=$((SECONDS + timeout_seconds))

  while (( SECONDS < deadline )); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 3
  done

  echo "Health check timeout: $url" >&2
  return 1
}

echo "Demo runtime tayyorlanmoqda..."

require_command docker
require_command curl
require_command perl

if ! docker compose version >/dev/null 2>&1; then
  echo "'docker compose' ishlamadi. Docker Compose plugin kerak." >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  if [[ ! -f .env.example ]]; then
    echo ".env ham, .env.example ham topilmadi." >&2
    exit 1
  fi
  cp .env.example .env
  echo ".env example'dan yaratildi."
fi

set_env_value "APP_DOMAIN" ""
set_env_value "DEBUG" "True"
set_env_value "ALLOWED_HOSTS" "127.0.0.1,localhost,testserver"
set_env_value "CSRF_TRUSTED_ORIGINS" ""

if [[ "$(env_value POSTGRES_DB)" == "" ]]; then
  set_env_value "POSTGRES_DB" "face_db"
fi
if [[ "$(env_value POSTGRES_USER)" == "" ]]; then
  set_env_value "POSTGRES_USER" "face_user"
fi
if [[ "$(env_value POSTGRES_PASSWORD)" == "" || "$(env_value POSTGRES_PASSWORD)" == "change-me" ]]; then
  set_env_value "POSTGRES_PASSWORD" "change-me"
fi

mkdir -p media .runtime_worker_previews .runtime_logs

if [[ ! -f backup.sql ]]; then
  echo "backup.sql topilmadi. Demo uchun shu fayl kerak." >&2
  exit 1
fi

if [[ ! -f ml_models/face_detection_yunet_2023mar.onnx ]]; then
  echo "ml_models/face_detection_yunet_2023mar.onnx topilmadi." >&2
  exit 1
fi

if [[ ! -f ml_models/w600k_r50.onnx ]]; then
  echo "ml_models/w600k_r50.onnx topilmadi." >&2
  exit 1
fi

echo "Core containerlar ko'tarilmoqda..."
docker compose up -d --build db web

echo "Web health kutilmoqda..."
wait_for_health "http://127.0.0.1:8000/health/" 240

echo "Backup restore qilinmoqda..."
./scripts/prod_import_backup.sh backup.sql --truncate

echo "Workerlar ko'tarilmoqda..."
./scripts/prod_start_workers.sh

echo "Yakuniy health tekshirilmoqda..."
wait_for_health "http://127.0.0.1:8000/health/" 120

echo
echo "Hammasi tayyor."
echo "Attendance: http://127.0.0.1:8000/attendance/"
echo "Monitor:    http://127.0.0.1:8000/camera/monitor/?backend=arcface"
echo "Health:     http://127.0.0.1:8000/health/"
echo
echo "Foydali buyruqlar:"
echo "  docker compose ps"
echo "  docker compose logs -f web"
echo "  docker compose logs -f worker_cam1"
echo
echo "To'xtatish:"
echo "  docker compose down"
