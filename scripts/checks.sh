#!/bin/sh
# Run every check that CI runs. Safe to run locally: it uses throwaway settings values.
set -eu

cd "$(dirname "$0")/.."

# Placeholders so Django can load its settings; real deployments set their own values.
export KH_SECRET_KEY="${KH_SECRET_KEY:-checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz}"
export KH_ALLOWED_HOSTS="${KH_ALLOWED_HOSTS:-localhost}"
export KH_DATA_DIR="${KH_DATA_DIR:-/tmp/kitchenhelper-checks-data}"

uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run bandit -q -c pyproject.toml -r .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py compilemessages
uv run pytest -m "not e2e" --cov --cov-report=term-missing
