#!/bin/sh
# Runs ON the preview server (copied there by the Preview workflow).
# First run: writes a throwaway .env with fresh random secrets. Later runs keep it.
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
  printf 'Address: http://%s\nAdmin email: admin@preview.example.org\nTemporary password: %s\n' \
    "$IP" "$PASS" > "$STATE/summary.txt"
fi

# Catalog source: the private repository when settings were sent, else the copy in the image.
sed -i '/^KH_CATALOG_/d' .env
if [ -f "$STATE/catalog.env" ]; then
  cat "$STATE/catalog.env" >> .env
else
  echo "KH_CATALOG_DIR=/app/starter-catalog" >> .env
fi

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
