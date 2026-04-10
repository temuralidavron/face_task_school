#!/bin/zsh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

LOG_DIR="$ROOT_DIR/.runtime_logs"
mkdir -p "$LOG_DIR"

PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python topilmadi: $PYTHON_BIN" >&2
  exit 1
fi

export DB_HOST="${DB_HOST:-127.0.0.1}"
export DB_PORT="${DB_PORT:-55433}"
export DB_USER="${DB_USER:-face_user}"
export DB_PASSWORD="${DB_PASSWORD:-change-me}"
export DB_NAME="${DB_NAME:-face_db}"
export DEBUG="${DEBUG:-True}"
export ALLOWED_HOSTS="${ALLOWED_HOSTS:-127.0.0.1,localhost,testserver}"

start_process() {
  local name="$1"
  local pid_file="$2"
  local log_file="$3"
  shift 3

  if [[ -f "$pid_file" ]]; then
    local existing_pid
    existing_pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [[ -n "$existing_pid" ]] && kill -0 "$existing_pid" 2>/dev/null; then
      echo "$name allaqachon ishlayapti: PID $existing_pid"
      return 0
    fi
    rm -f "$pid_file"
  fi

  nohup "$@" >"$log_file" 2>&1 < /dev/null &
  local new_pid=$!
  echo "$new_pid" >"$pid_file"
  echo "$name ishga tushdi: PID $new_pid"
}

start_process \
  "django" \
  "$LOG_DIR/django.pid" \
  "$LOG_DIR/django.log" \
  "$PYTHON_BIN" manage.py runserver 127.0.0.1:8000 --noreload

for camera_id in {1..11}; do
  start_process \
    "worker_cam${camera_id}" \
    "$LOG_DIR/worker_cam${camera_id}.pid" \
    "$LOG_DIR/worker_cam${camera_id}.log" \
    "$PYTHON_BIN" manage.py run_attendance_worker \
      --source "https://edu-api.devel.uz/cam${camera_id}/video1_stream.m3u8" \
      --backend arcface \
      --camera-id "$camera_id"
done

echo
echo "Monitor URL: http://127.0.0.1:8000/camera/monitor/?backend=arcface"
echo "Attendance URL: http://127.0.0.1:8000/attendance/"
echo "Loglar: $LOG_DIR"
