"""Django settings for KitchenHelper.

Every deployment value comes from a ``KH_*`` environment variable (see ``.env.example``).
Required secrets fail fast at start-up, naming the variable but never its value.
"""

import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from kitchenhelper import env

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Core -----------------------------------------------------------------------------------
MIN_SECRET_KEY_LENGTH = 50
SECRET_KEY = env.required("KH_SECRET_KEY")
if len(SECRET_KEY) < MIN_SECRET_KEY_LENGTH:
    raise ImproperlyConfigured(
        f"KH_SECRET_KEY must be at least {MIN_SECRET_KEY_LENGTH} characters long "
        "(see .env.example for a command that makes one)"
    )
# Request bodies larger than this are refused before they are read (catalog files are far smaller).
MAX_REQUEST_BYTES = 5 * 1024 * 1024
DEBUG = env.flag("KH_DEBUG")
# Loopback names are always allowed so the container health check can reach the app.
ALLOWED_HOSTS = [*env.required_csv_list("KH_ALLOWED_HOSTS"), "127.0.0.1", "localhost"]
CSRF_TRUSTED_ORIGINS = env.csv_list("KH_CSRF_TRUSTED_ORIGINS")
HTTPS = env.flag("KH_HTTPS")
BEHIND_PROXY = env.flag("KH_BEHIND_PROXY")

INSTALLED_APPS = [
    "core",  # first, so its admin/base_site.html replaces the stock one
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "households",
    "inventory",
    "recipes",
    "plans",
    "groceries",
    "suggestions",
    "catalog",
    "curation",
    "backups",
]

MIDDLEWARE = [
    "core.middleware.RequestSizeLimitMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.UserLanguageMiddleware",
    "core.middleware.PrefetchMiddleware",
    "accounts.middleware.ForcePasswordChangeMiddleware",
    # After every middleware that can turn a request away: only a change that ran is recorded.
    "core.middleware.ProcessedRequestMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "kitchenhelper.urls"
WSGI_APPLICATION = "kitchenhelper.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database (SQLite in WAL mode by default; KH_DATABASE_URL can point elsewhere) ----------
DATA_DIR = Path(env.optional("KH_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

SQLITE_INIT_COMMAND = (
    "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;"
)

DATABASES: dict[str, dict[str, Any]] = {
    "default": dict(
        dj_database_url.parse(
            env.optional("KH_DATABASE_URL") or f"sqlite:///{DATA_DIR / 'db.sqlite3'}",
            conn_max_age=60,
        )
    )
}
if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    DATABASES["default"]["OPTIONS"] = {
        "transaction_mode": "IMMEDIATE",
        "init_command": SQLITE_INIT_COMMAND,
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Backups (SQLite file only; other databases are backed up with their own tools) -----------
_database_name = str(DATABASES["default"].get("NAME", ""))
BACKUP_DB_PATH = (
    _database_name
    if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
    and _database_name not in ("", ":memory:")
    else ""
)
BACKUP_DIR = Path(env.optional("KH_BACKUP_DIR", str(DATA_DIR / "backups")))
BACKUP_HOUR = env.integer("KH_BACKUP_HOUR", 3)
BACKUP_KEEP = env.integer("KH_BACKUP_KEEP", 14)
# Pages one tap away are fetched in the background so they open offline (see docs/operations.md).
OFFLINE_PREFETCH = env.flag("KH_OFFLINE_PREFETCH", True)
BACKUP_MAX_AGE_HOURS = env.integer("KH_BACKUP_MAX_AGE_HOURS", 36)
if not 0 <= BACKUP_HOUR <= 23:
    raise ImproperlyConfigured("KH_BACKUP_HOUR must be a whole number from 0 to 23")
if BACKUP_MAX_AGE_HOURS < 1:
    raise ImproperlyConfigured("KH_BACKUP_MAX_AGE_HOURS must be at least 1")
if BACKUP_KEEP < 1:
    raise ImproperlyConfigured("KH_BACKUP_KEEP must be at least 1")

AUTH_USER_MODEL = "accounts.User"

# --- Starter catalog source (a local folder wins over GitHub; empty means no seeding) ----------
CATALOG_DIR = env.optional("KH_CATALOG_DIR")
CATALOG_GITHUB_REPO = env.optional("KH_CATALOG_GITHUB_REPO")
CATALOG_GITHUB_PATH = env.optional("KH_CATALOG_GITHUB_PATH")
CATALOG_GITHUB_REF = env.optional("KH_CATALOG_GITHUB_REF")
CATALOG_GITHUB_TOKEN = env.optional("KH_CATALOG_GITHUB_TOKEN")

# --- Rate limits (count POST requests; limits are per worker process, see docs/operations.md) -
RATELIMIT_LOGIN_EMAIL = "5/15m"
RATELIMIT_LOGIN_IP = "30/15m"
RATELIMIT_RESET_EMAIL = "3/h"
RATELIMIT_RESET_IP = "10/h"
RATELIMIT_INVITE_IP = "30/h"

# --- Sign-in redirects (URL names) ---------------------------------------------------------
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "households:list"
LOGOUT_REDIRECT_URL = "accounts:login"

# --- Passwords ------------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_RESET_TIMEOUT = int(timedelta(days=1).total_seconds())

# --- Internationalisation -------------------------------------------------------------------
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("fr", "Français")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = env.optional("KH_TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

# --- Static files ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --- Email ----------------------------------------------------------------------------------
EMAIL_HOST = env.optional("KH_EMAIL_HOST")
DEFAULT_FROM_EMAIL = env.optional("KH_DEFAULT_FROM_EMAIL", "KitchenHelper <noreply@localhost>")
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = env.integer("KH_EMAIL_PORT", 587)
    EMAIL_HOST_USER = env.optional("KH_EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env.optional("KH_EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = env.flag("KH_EMAIL_USE_TLS", default=True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    logger.warning("KH_EMAIL_HOST is not set: emails are printed to the log, not sent")

# --- Security -------------------------------------------------------------------------------
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
SESSION_COOKIE_HTTPONLY = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if BEHIND_PROXY else None
if HTTPS:
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
    SECURE_HSTS_SECONDS = env.integer("KH_HSTS_SECONDS", 3600)

# --- Logging --------------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env.optional("KH_LOG_LEVEL", "INFO")},
}
