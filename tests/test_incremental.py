import pytest


def test_django_boots():
    from django.conf import settings

    assert settings.USE_TZ is True
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"


@pytest.mark.django_db
def test_event_storage_and_identity():
    from django.db import IntegrityError, transaction
    from django.utils import timezone

    from earthquakes.models import Earthquake

    now = timezone.now()
    values = dict(occurred_at=now, source_updated_at=now, longitude=0, latitude=0)
    row = Earthquake.objects.create(source_id="prototype-identity", **values)
    row.refresh_from_db()

    assert row.magnitude is None
    assert row.id is not None
    
    with pytest.raises(IntegrityError), transaction.atomic():
        Earthquake.objects.create(source_id="prototype-identity", **values)


@pytest.mark.django_db
def test_checkpoint_starts_without_success():
    from django.utils import timezone

    from earthquakes.models import SyncState

    now = timezone.now()
    state = SyncState.objects.create(history_start=now, completed_until=now)
    
    assert state.pk == "usgs"
    assert state.last_success_at is None


@pytest.mark.django_db
def test_run_defaults_and_latest_order():
    from django.utils import timezone

    from earthquakes.models import SyncRun

    now = timezone.now()
    first = SyncRun.objects.create(range_start=now, range_end=now)
    second = SyncRun.objects.create(range_start=now, range_end=now)
    
    assert SyncRun.objects.first().pk == second.pk
    assert first.status == "running"
    assert (first.processed, first.rejected, first.windows) == (0, 0, 0)
    assert first.rejection_sample == []


def test_number_and_timestamp_validation():
    from earthquakes.ingestion import number, timestamp

    assert number(4) == 4.0
    assert number(None, optional=True) is None
    assert timestamp(0).isoformat() == "1970-01-01T00:00:00+00:00"
    for value in (True, "4", float("nan"), float("inf"), None):
        with pytest.raises(ValueError):
            number(value)
