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
