#!/bin/sh
# Runs ON the preview server (copied there by the Preview workflow).
# First run: writes a throwaway .env with fresh random secrets. Later runs keep it.
# Settings sent by the workflow (catalog repository, admin password) are in $STATE/server.env.
set -eu

cd /opt/kitchenhelper
STATE=/opt/kh-preview
mkdir -p "$STATE"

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
KH_PORT=80
KH_BIND=0.0.0.0
ENV
fi

# Apply the settings sent by the workflow, replacing any earlier value of the same name.
if [ -f "$STATE/server.env" ]; then
  while IFS='=' read -r key _; do
    [ -n "$key" ] && sed -i "/^$key=/d" .env
  done < "$STATE/server.env"
  cat "$STATE/server.env" >> .env
fi
# Catalog source: the private repository when configured, else the copy inside the image.
if ! grep -q '^KH_CATALOG_GITHUB_REPO=' .env; then
  sed -i '/^KH_CATALOG_DIR=/d' .env
  echo "KH_CATALOG_DIR=/app/starter-catalog" >> .env
fi

# What the workflow shows you. A saved password is never printed back.
IP=$(grep '^KH_ALLOWED_HOSTS=' .env | cut -d= -f2- | cut -d, -f1)
if grep -q '^KH_ADMIN_MUST_CHANGE_PASSWORD=false' .env; then
  PASSWORD_LINE="Password: the PREVIEW_ADMIN_PASSWORD secret you saved in GitHub"
else
  PASSWORD_LINE="Temporary password: $(grep '^KH_ADMIN_PASSWORD=' .env | cut -d= -f2-)"
fi
printf 'Address: http://%s\nAdmin email: admin@preview.example.org\n%s\n' \
  "$IP" "$PASSWORD_LINE" > "$STATE/summary.txt"

docker compose up -d --build web

for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1/healthz >/dev/null 2>&1; then
    exit 0
  fi
  sleep 3
done
docker compose logs --tail 60 web >&2
echo "The preview did not become healthy in time." >&2
exit 1
