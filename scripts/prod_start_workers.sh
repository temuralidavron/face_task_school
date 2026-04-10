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

CAMERA_IDS_RAW="${1:-$(env_value ATTENDANCE_CAMERA_IDS)}"
if [[ -z "$CAMERA_IDS_RAW" ]]; then
  CAMERA_IDS_RAW="1,2,3,4,5,6,7,8,9,10,11"
fi

IFS=',' read -r -a CAMERA_IDS <<< "$CAMERA_IDS_RAW"
SERVICES=()

for raw_id in "${CAMERA_IDS[@]}"; do
  camera_id="$(printf '%s' "$raw_id" | xargs)"
  if [[ -z "$camera_id" ]]; then
    continue
  fi
  if [[ ! "$camera_id" =~ ^[0-9]+$ ]]; then
    echo "Noto'g'ri camera id: $camera_id" >&2
    exit 1
  fi
  SERVICES+=("worker_cam${camera_id}")
done

if [[ "${#SERVICES[@]}" -eq 0 ]]; then
  echo "Ishga tushirish uchun worker topilmadi." >&2
  exit 1
fi

docker compose --profile attendance up -d "${SERVICES[@]}"
docker compose ps "${SERVICES[@]}"

echo
echo "Workerlar ishga tushdi: ${SERVICES[*]}"
