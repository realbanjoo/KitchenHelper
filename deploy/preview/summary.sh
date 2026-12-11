#!/bin/sh
# Preview hook (summary): the sign-in details shown after the address. A saved password is never
# printed back.
set -eu
echo "Admin email: admin@preview.example.org"
if grep -q '^KH_ADMIN_MUST_CHANGE_PASSWORD=false' .env; then
  echo "Password: the PREVIEW_ADMIN_PASSWORD secret you saved in GitHub"
else
  echo "Temporary password: $(grep '^KH_ADMIN_PASSWORD=' .env | cut -d= -f2-)"
fi
