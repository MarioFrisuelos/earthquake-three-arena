import pytest


def test_django_boots():
    from django.conf import settings

    assert settings.USE_TZ is True
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
