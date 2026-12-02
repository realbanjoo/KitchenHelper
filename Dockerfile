# syntax=docker/dockerfile:1

# --- Build stage: install dependencies, compile translations, collect static files ---------
FROM python:3.15-slim AS build
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
# Throwaway values so Django can load its settings during the build; nothing is kept.
RUN KH_SECRET_KEY=build-time-placeholder-not-a-secret-0123456789-abcdefghijklmnop KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/build-data \
    /app/.venv/bin/python manage.py compilemessages \
    && KH_SECRET_KEY=build-time-placeholder-not-a-secret-0123456789-abcdefghijklmnop KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/build-data \
    /app/.venv/bin/python manage.py collectstatic --noinput

# --- Runtime stage: small image, non-root user ----------------------------------------------
FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" KH_DATA_DIR=/data KH_BACKUP_DIR=/backups
# /data and /backups are created owned by the app user so named volumes inherit that ownership.
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data /backups \
    && chown app:app /data /backups
WORKDIR /app
COPY --from=build --chown=app:app /app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
