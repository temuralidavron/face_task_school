#!/bin/sh
set -eu

wait_for_db() {
python - <<'PY'
import os
import socket
import sys
import time

host = os.getenv("DB_HOST", os.getenv("POSTGRES_HOST", "db"))
port = int(os.getenv("DB_PORT", os.getenv("POSTGRES_PORT", "5432")))
deadline = time.time() + 90
last_error = "database is not reachable yet"

while time.time() < deadline:
    try:
        with socket.create_connection((host, port), timeout=2):
            sys.exit(0)
    except OSError as exc:
        last_error = str(exc)
        time.sleep(2)

print(f"Database connection failed: {last_error}", file=sys.stderr)
sys.exit(1)
PY
}

run_web() {
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput

    exec gunicorn config.wsgi:application \
        --bind 0.0.0.0:8000 \
        --worker-class gthread \
        --workers "${GUNICORN_WORKERS:-2}" \
        --threads "${GUNICORN_THREADS:-4}" \
        --timeout "${GUNICORN_TIMEOUT:-300}"
}

run_worker() {
    : "${ATTENDANCE_SOURCE:?ATTENDANCE_SOURCE is required for worker mode}"
    : "${ATTENDANCE_CAMERA_ID:?ATTENDANCE_CAMERA_ID is required for worker mode}"

    exec python manage.py run_attendance_worker \
        --source "${ATTENDANCE_SOURCE}" \
        --backend "${ATTENDANCE_BACKEND:-${FACE_RECOGNITION_BACKEND:-arcface}}" \
        --camera-id "${ATTENDANCE_CAMERA_ID}" \
        --frame-interval "${ATTENDANCE_FRAME_INTERVAL:-0.18}"
}

run_manage() {
    exec python manage.py "$@"
}

role="${1:-web}"
if [ "$#" -gt 0 ]; then
    shift
fi

wait_for_db

case "$role" in
    web)
        run_web
        ;;
    worker)
        run_worker
        ;;
    manage)
        run_manage "$@"
        ;;
    *)
        exec "$role" "$@"
        ;;
esac
