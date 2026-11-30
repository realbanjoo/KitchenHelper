#!/bin/sh
# Start-up sequence for the web container: migrate, create the first admin, load the catalog,
# then run the web server.
set -eu

cd /app

python manage.py migrate --noinput

# These commands arrive in later checkpoints; run each one only when it exists.
if python manage.py help seed_admin >/dev/null 2>&1; then
    python manage.py seed_admin
fi

# A catalog problem (GitHub unreachable, bad token) must never stop the app from starting.
if python manage.py help seed_catalog >/dev/null 2>&1; then
    python manage.py seed_catalog || echo "WARNING: catalog seeding failed; continuing without it"
fi

exec gunicorn kitchenhelper.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${KH_WEB_WORKERS:-2}" \
    --access-logfile -
