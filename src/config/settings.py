import os

# Security: local development defaults; DEBUG stays off.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "prototype-local-only")
DEBUG = False
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,api").split(",")
ALLOWED_HOSTS = [host.strip() for host in ALLOWED_HOSTS if host.strip()]

# NOTE: This public read-only service does not need Django admin, users or sessions
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "rest_framework",
    "drf_spectacular",
    "earthquakes",
]

# Middleware: security headers, request timing and normal Django HTTP handling
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "earthquakes.middleware.RequestTimingMiddleware",
    "django.middleware.common.CommonMiddleware",
]

# Routing and templates: URL entry point, Gunicorn entry point and browsable API
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
    },
]
WSGI_APPLICATION = "config.wsgi.application"

# DB config for postgresql
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "NAME": os.environ.get("POSTGRES_DB", "quakes"),
        "USER": os.environ.get("POSTGRES_USER", "quakes"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "quakes-local-only"),
        "CONN_MAX_AGE": 0,
    },
}

TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# NOTE: Import history: first load 90 days, then replay 7 recent days for corrections.
# NOTE: IMPORTANT -> Set both to at least one day so an accidental zero does not disable imports.
IMPORT_DAYS = max(1, int(os.environ.get("IMPORT_DAYS", "90")))
OVERLAP_DAYS = max(1, int(os.environ.get("OVERLAP_DAYS", "7")))


# Logging
# Send app and import progress messages to Docker cli logs
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PAGINATION_CLASS": "earthquakes.pagination.EarthquakePagination",
    "PAGE_SIZE": 100,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

#   =============================================
##  SYNC & CELERY config related
#   =============================================

SYNC_INTERVAL_SECONDS = max(60, int(os.environ.get("SYNC_INTERVAL_SECONDS", "3600")))

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_IGNORE_RESULT = True  # discards broker task results

CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True

CELERY_TASK_SOFT_TIME_LIMIT = 17400
CELERY_TASK_TIME_LIMIT = 18000
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 21600}

CELERY_BEAT_SCHEDULE = {
    "refresh-earthquakes": {
        "task": "earthquakes.sync",
        "schedule": SYNC_INTERVAL_SECONDS,
    },
}


# API documentation -> Swagger UI
SPECTACULAR_SETTINGS = {
    "TITLE": "Earthquake Three Arena API",
    "DESCRIPTION": "Public, read-only USGS earthquake data. Cursor order is newest stored ID first.",
    "VERSION": "0.3.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_SETTINGS": {"deepLinking": True, "supportedSubmitMethods": ["get"]},
}
