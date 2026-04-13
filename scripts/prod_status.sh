#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

docker compose ps

echo
echo "Core health URL: http://127.0.0.1:8000/health/"
echo "Worker log namunalari:"
echo "  docker compose logs -f worker_cam1"
echo "  docker compose logs -f web"
echo "  docker compose logs -f nginx"
echo "TLS yangilash: ./scripts/prod_renew_cert.sh"
