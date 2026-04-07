#!/bin/sh
set -eu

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

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --worker-class gthread \
    --workers "${GUNICORN_WORKERS:-2}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout "${GUNICORN_TIMEOUT:-300}"
