#!/bin/sh
# Preview hook (report): did the catalog load, and from where? Exit 0 means yes.
set -eu
LOG=$(docker compose -p "$PREVIEW_PROJECT" logs --no-log-prefix "$PREVIEW_SERVICE" 2>&1 \
  | grep -iE 'catalog|seeding|already there' | tail -n 8 || true)
printf '%s\n' "$LOG"
if grep -q '^KH_CATALOG_GITHUB_TOKEN=.' .env; then FLAG=--expect-github; else FLAG=--no-github; fi
printf '%s\n' "$LOG" | python3 deploy/preview/catalog_report.py "$FLAG"
