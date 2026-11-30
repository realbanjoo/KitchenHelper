#!/bin/sh
# Prove that a backup from one instance restores onto a second, empty instance ("second VM").
# Needs a running Docker daemon. It refuses to run if a ".env" file already exists.
#
#   ./scripts/restore_rehearsal.sh
set -eu

cd "$(dirname "$0")/.."

if [ -e .env ]; then
    echo "A .env file already exists; move it away before running the rehearsal." >&2
    exit 2
fi

A="kh-rehearsal-a-$$"
B="kh-rehearsal-b-$$"
PORT_A="${KH_REHEARSAL_PORT_A:-18001}"
PORT_B="${KH_REHEARSAL_PORT_B:-18002}"
WORK="$(mktemp -d)"
SECRET="$(head -c 64 /dev/urandom | base64 | tr -d '\n=+/')"
ADMIN_PASSWORD="Rehearsal-$(head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9')-pass"

cleanup() {
    docker compose -p "$A" down -v --remove-orphans >/dev/null 2>&1 || true
    docker compose -p "$B" down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$WORK" .env
}
trap cleanup EXIT

cat > .env <<EOF
KH_SECRET_KEY=${SECRET}
KH_ALLOWED_HOSTS=localhost
KH_ADMIN_EMAIL=admin@example.org
KH_ADMIN_PASSWORD=${ADMIN_PASSWORD}
KH_BIND=127.0.0.1
KH_CATALOG_DIR=/app/starter-catalog
EOF

wait_healthy() {
    # wait_healthy port
    i=0
    until curl -fsS "http://127.0.0.1:$1/healthz" >/dev/null 2>&1; do
        i=$((i + 1))
        if [ "$i" -gt 90 ]; then
            echo "FAIL - the app on port $1 did not become healthy" >&2
            exit 1
        fi
        sleep 2
    done
}

shell_a() { docker compose -p "$A" exec -T web python manage.py shell -c "$1"; }
shell_b() { docker compose -p "$B" exec -T web python manage.py shell -c "$1"; }

echo "Instance A: starting and creating some data..."
KH_PORT="$PORT_A" docker compose -p "$A" up -d --build
wait_healthy "$PORT_A"
shell_a "
from accounts.models import User
from households.services import create_household
admin = User.objects.get(is_superuser=True)
create_household(creator=admin, name='Rehearsal household')
"

echo "Instance A: writing a backup and copying it out..."
docker compose -p "$A" exec -T web python manage.py backup_db
docker compose -p "$A" cp backup:/backups/. "$WORK/backups"
BACKUP="$(ls "$WORK"/backups/kitchenhelper-*.sqlite3 | head -n 1)"
echo "Backup: $(basename "$BACKUP")"

echo "Instance B (an empty machine): restoring the backup before the first start..."
docker compose -p "$B" build web >/dev/null
KH_PORT="$PORT_B" docker compose -p "$B" run --rm --no-deps \
    -v "$WORK/backups:/restore:ro" --entrypoint python web \
    manage.py restore_db --file "/restore/$(basename "$BACKUP")" --yes
KH_PORT="$PORT_B" docker compose -p "$B" up -d
wait_healthy "$PORT_B"

echo "Checking instance B has instance A's data..."
households="$(shell_b "from households.models import Household; print(Household.objects.filter(name='Rehearsal household').count())" | tail -n 1)"
ingredients="$(shell_b "from catalog.models import Ingredient; print(Ingredient.objects.count() >= 100)" | tail -n 1)"
admins="$(shell_b "from accounts.models import User; print(User.objects.filter(is_superuser=True).count())" | tail -n 1)"

[ "$households" = "1" ] || { echo "FAIL - the household did not come across" >&2; exit 1; }
[ "$ingredients" = "True" ] || { echo "FAIL - the catalog did not come across" >&2; exit 1; }
[ "$admins" = "1" ] || { echo "FAIL - expected exactly one admin on B" >&2; exit 1; }

echo "Restore rehearsal passed."
