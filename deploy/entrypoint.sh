#!/bin/sh
# Start-up sequence for the web container: migrate, create the first admin, load the catalog,
# then run the web server.
set -eu

cd /app

python manage.py migrate --noinput

# Creates the first admin only while no admin exists; stops start-up if its settings are missing.
python manage.py seed_admin

# A catalog problem (GitHub unreachable, bad token) must never stop the app from starting.
python manage.py seed_catalog || echo "WARNING: catalog seeding failed; continuing without it"

exec gunicorn kitchenhelper.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${KH_WEB_WORKERS:-2}" \
    --access-logfile - \
    --logger-class core.gunicorn_logging.RedactingLogger
