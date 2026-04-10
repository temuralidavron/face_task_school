#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

MODE="${1:-sync-missing}"

run_manage() {
  docker compose run --rm web manage "$@"
}

case "$MODE" in
  audit)
    run_manage audit_attendance_setup
    ;;
  sync-missing)
    run_manage audit_attendance_setup
    run_manage sync_face_data_arcface_embeddings --only-missing
    run_manage audit_attendance_setup
    ;;
  force-sync)
    run_manage sync_face_data_arcface_embeddings --force
    run_manage audit_attendance_setup
    ;;
  dataset-match)
    run_manage generate_arcface_embeddings
    run_manage audit_attendance_setup
    ;;
  *)
    echo "Noto'g'ri mode: $MODE" >&2
    echo "Mumkin variantlar: audit | sync-missing | force-sync | dataset-match" >&2
    exit 1
    ;;
esac

echo
echo "ArcFace tayyorlash bosqichi tugadi: $MODE"
