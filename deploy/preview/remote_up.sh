#!/bin/sh
# Runs ON the preview server (the Preview workflow copies the project to
# /opt/kh/<name>/src and calls this script there: sh deploy/preview/remote_up.sh <name>).
#
# Several previews live side by side on one server. Each name gets its own folder, its own Docker
# project (and so its own volumes and database) and its own port, starting at 8001.
#
# First run for a name: writes a throwaway .env with fresh random secrets. Later runs keep it.
# Settings the workflow sent (catalog repository, admin password) are in <state>/server.env and are
# applied on EVERY run, so a secret changed in GitHub is what gets deployed.
set -eu

NAME=${1:-}
case "$NAME" in
  ""|*[!a-z0-9-]*) echo "Bad preview name: use lowercase letters, digits and dashes." >&2; exit 2 ;;
esac

ROOT=${KH_PREVIEW_ROOT:-/opt}
BASE=$ROOT/kh
STATE=$ROOT/kh-preview
DIR=$BASE/$NAME
FIRST_PORT=8001
LAST_PORT=8099
HEALTH_TRIES=${KH_PREVIEW_HEALTH_TRIES:-60}
HEALTH_WAIT=${KH_PREVIEW_HEALTH_WAIT:-3}

cd "$DIR/src"
mkdir -p "$STATE"

# --- This preview's port: kept once chosen, else the first one nobody else uses ----------------
if [ -f "$DIR/port" ]; then
  PORT=$(cat "$DIR/port")
else
  PORT=$FIRST_PORT
  while [ "$PORT" -le "$LAST_PORT" ]; do
    if ! cat "$BASE"/*/port 2>/dev/null | grep -qx "$PORT"; then
      break
    fi
    PORT=$((PORT + 1))
  done
  if [ "$PORT" -gt "$LAST_PORT" ]; then
    echo "No free port left for another preview (limit $LAST_PORT)." >&2
    exit 1
  fi
  echo "$PORT" > "$DIR/port"
fi

# --- Settings -----------------------------------------------------------------------------------
if [ ! -f .env ]; then
  IP=$(curl -fsS http://169.254.169.254/hetzner/v1/metadata/public-ipv4)
  SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(64))")
  PASS=$(python3 -c "import secrets; print(secrets.token_urlsafe(18))")
  umask 077
  cat > .env <<ENV
KH_SECRET_KEY=$SECRET
KH_ALLOWED_HOSTS=$IP,localhost
KH_ADMIN_EMAIL=admin@preview.example.org
KH_ADMIN_NAME=Preview Admin
KH_ADMIN_PASSWORD=$PASS
KH_BIND=0.0.0.0
ENV
fi
# Port and image name are per preview, so previews never share a port or overwrite each other's image.
sed -i '/^KH_PORT=/d;/^KH_IMAGE=/d' .env
printf 'KH_PORT=%s\nKH_IMAGE=kitchenhelper:preview-%s\n' "$PORT" "$NAME" >> .env

# Apply the settings sent by the workflow, replacing any earlier value of the same name.
if [ -f "$STATE/server.env" ]; then
  while IFS='=' read -r key _; do
    [ -n "$key" ] && sed -i "/^$key=/d" .env
  done < "$STATE/server.env"
  cat "$STATE/server.env" >> .env
fi
# Catalog source: the private repository when configured, else the copy inside the image.
# The app prefers KH_CATALOG_DIR over GitHub, so it must be gone whenever a repository is set
# (it may be left over from an earlier deploy made before the token was saved).
sed -i '/^KH_CATALOG_DIR=/d' .env
if ! grep -q '^KH_CATALOG_GITHUB_REPO=' .env; then
  echo "KH_CATALOG_DIR=/app/starter-catalog" >> .env
fi

# --- What the workflow shows you. A saved password is never printed back. -------------------------
IP=$(grep '^KH_ALLOWED_HOSTS=' .env | cut -d= -f2- | cut -d, -f1)
if grep -q '^KH_ADMIN_MUST_CHANGE_PASSWORD=false' .env; then
  PASSWORD_LINE="Password: the PREVIEW_ADMIN_PASSWORD secret you saved in GitHub"
else
  PASSWORD_LINE="Temporary password: $(grep '^KH_ADMIN_PASSWORD=' .env | cut -d= -f2-)"
fi
printf 'Address: http://%s:%s\nAdmin email: admin@preview.example.org\n%s\n' \
  "$IP" "$PORT" "$PASSWORD_LINE" > "$DIR/summary.txt"
date +%s > "$DIR/touched"

# --- Start it -----------------------------------------------------------------------------------
docker compose -p "kh-$NAME" up -d --build web

TRY=0
while [ "$TRY" -lt "$HEALTH_TRIES" ]; do
  if curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then
    # Make sure the admin account has the password from the settings, even if the container was
    # not recreated (the database, and the admin in it, outlive redeploys).
    docker compose -p "kh-$NAME" exec -T web python manage.py seed_admin
    exit 0
  fi
  TRY=$((TRY + 1))
  sleep "$HEALTH_WAIT"
done
docker compose -p "kh-$NAME" logs --tail 60 web >&2
echo "The preview did not become healthy in time." >&2
exit 1
