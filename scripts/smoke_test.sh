#!/bin/sh
# Build and start KitchenHelper with throwaway settings, check the main pages and the seeded
# data, then remove everything it created. Needs a running Docker daemon.
#
#   ./scripts/smoke_test.sh
#
# It refuses to run if a ".env" file already exists, so it can never overwrite your settings.
set -eu

cd "$(dirname "$0")/.."

if [ -e .env ]; then
    echo "A .env file already exists; move it away before running the smoke test." >&2
    exit 2
fi

PROJECT="kh-smoke-$$"
PORT="${KH_SMOKE_PORT:-18000}"
BASE="http://127.0.0.1:${PORT}"
SECRET="$(head -c 64 /dev/urandom | base64 | tr -d '\n=+/')"
ADMIN_PASSWORD="Smoke-$(head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9')-pass"

cleanup() {
    docker compose -p "$PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
    rm -f .env
}
trap cleanup EXIT

cat > .env <<EOF
KH_SECRET_KEY=${SECRET}
KH_ALLOWED_HOSTS=localhost
KH_ADMIN_EMAIL=admin@example.org
KH_ADMIN_NAME=Smoke Admin
KH_ADMIN_PASSWORD=${ADMIN_PASSWORD}
KH_BIND=127.0.0.1
KH_PORT=${PORT}
KH_CATALOG_DIR=/app/starter-catalog
EOF

check() {
    # check "description" command...
    description="$1"
    shift
    if "$@" >/dev/null 2>&1; then
        echo "PASS - ${description}"
    else
        echo "FAIL - ${description}" >&2
        docker compose -p "$PROJECT" logs --tail 40 web >&2 || true
        exit 1
    fi
}

echo "Building and starting (this takes a few minutes the first time)..."
docker compose -p "$PROJECT" up -d --build

echo "Waiting for the app to answer..."
i=0
until curl -fsS "${BASE}/healthz" >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -gt 90 ]; then
        echo "FAIL - the app did not become healthy in 3 minutes" >&2
        docker compose -p "$PROJECT" logs --tail 60 web >&2 || true
        exit 1
    fi
    sleep 2
done

check "health check answers ok" sh -c "curl -fsS ${BASE}/healthz | grep -q '\"ok\"'"
check "sign-in page is served" curl -fsS "${BASE}/accounts/login/"
check "web app manifest is served" sh -c "curl -fsS ${BASE}/manifest.webmanifest | grep -q standalone"
check "service worker is served" curl -fsS "${BASE}/sw.js"
check "French interface is available" sh -c \
    "curl -fsS -H 'Accept-Language: fr' ${BASE}/accounts/login/ | grep -q 'Se connecter'"
check "the first admin was created" sh -c \
    "docker compose -p ${PROJECT} exec -T web python manage.py shell -c \
     'from accounts.models import User; print(User.objects.filter(is_superuser=True).count())' \
     | grep -q '^1'"
check "the starter catalog was loaded" sh -c \
    "docker compose -p ${PROJECT} exec -T web python manage.py shell -c \
     'from catalog.models import Ingredient; print(Ingredient.objects.count() >= 100)' | grep -q True"
check "the backup service is running" sh -c \
    "docker compose -p ${PROJECT} ps --status running --services | grep -q '^backup\$'"
check "a backup can be written" docker compose -p "$PROJECT" exec -T web python manage.py backup_db

echo "Smoke test passed."
