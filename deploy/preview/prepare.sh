#!/bin/sh
# Preview hook (pre_start), run in the app folder with the final .env: turns the secrets sent by the
# workflow into KitchenHelper settings. Nothing here prints a secret.
set -eu

has() { grep -q "^$1=." .env; }
drop() { sed -i "/^$1=/d" .env; }

# A fixed admin password chosen once as the PREVIEW_ADMIN_PASSWORD secret. SYNC makes every deploy
# set the admin's password from it, even on a server whose database already has the admin.
if has PREVIEW_ADMIN_PASSWORD; then
  PASSWORD=$(grep '^PREVIEW_ADMIN_PASSWORD=' .env | tail -n 1 | cut -d= -f2-)
  if [ "${#PASSWORD}" -lt 12 ]; then
    echo "PREVIEW_ADMIN_PASSWORD must be at least 12 characters." >&2
    exit 1
  fi
  drop KH_ADMIN_PASSWORD; drop KH_ADMIN_MUST_CHANGE_PASSWORD; drop KH_ADMIN_SYNC_PASSWORD
  {
    printf 'KH_ADMIN_PASSWORD=%s\n' "$PASSWORD"
    echo "KH_ADMIN_MUST_CHANGE_PASSWORD=false"
    echo "KH_ADMIN_SYNC_PASSWORD=true"
  } >> .env
  drop PREVIEW_ADMIN_PASSWORD
fi

# Catalog source: the private repository when both repository and token are set, else the copy
# inside the image. The app prefers KH_CATALOG_DIR over GitHub, so it must be gone whenever the
# repository is used (it may be left over from an earlier deploy made before the token was saved).
drop KH_CATALOG_DIR
if ! (has KH_CATALOG_GITHUB_REPO && has KH_CATALOG_GITHUB_TOKEN); then
  drop KH_CATALOG_GITHUB_REPO; drop KH_CATALOG_GITHUB_TOKEN
  echo "KH_CATALOG_DIR=/app/starter-catalog" >> .env
fi
