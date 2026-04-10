#!/bin/zsh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT_DIR/.runtime_logs"

if [[ ! -d "$LOG_DIR" ]]; then
  echo "Runtime log katalogi topilmadi: $LOG_DIR"
  exit 0
fi

stop_from_pid_file() {
  local name="$1"
  local pid_file="$2"

  if [[ ! -f "$pid_file" ]]; then
    return 0
  fi

  local pid
  pid="$(cat "$pid_file" 2>/dev/null || true)"
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    echo "$name to'xtatildi: PID $pid"
  else
    echo "$name uchun eski PID fayl tozalandi"
  fi

  rm -f "$pid_file"
}

stop_from_pid_file "django" "$LOG_DIR/django.pid"

for camera_id in {1..11}; do
  stop_from_pid_file "worker_cam${camera_id}" "$LOG_DIR/worker_cam${camera_id}.pid"
done
