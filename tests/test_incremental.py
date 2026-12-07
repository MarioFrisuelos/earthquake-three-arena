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


def test_normalize_one_record():
    import copy
    import json
    from pathlib import Path

    from earthquakes.ingestion import normalize

    features = json.loads(Path("tests/fixtures/usgs.json").read_text())["features"]
    row = normalize(features[0])

    assert row["source_id"] == "test-earthquake-1"
    assert row["longitude"] == -120.5
    assert row["latitude"] == 35.2
    assert row["occurred_at"].utcoffset().total_seconds() == 0

    optional = normalize(features[1])

    assert optional["magnitude"] is None
    assert optional["place"] == optional["source_url"] == ""

    bad = copy.deepcopy(features[0])
    bad["geometry"]["coordinates"][1] = 91
    with pytest.raises(ValueError, match="coordinates"):
        normalize(bad)


def test_batch_rejects_bad_records_and_keeps_newest():
    import copy
    import json
    from pathlib import Path

    from earthquakes.ingestion import validated_batch

    features = json.loads(Path("tests/fixtures/usgs.json").read_text())["features"]
    corrected = copy.deepcopy(features[0])
    corrected["properties"].update(updated=1796260000000, mag=5.5)
    rows, rejected, sample = validated_batch([corrected, features[0], features[1], {}])

    assert len(rows) == 2
    assert rows[0]["magnitude"] == 5.5
    assert rejected == 1
    assert len(sample) == 1


@pytest.mark.django_db(transaction=True)
def test_upsert_repeat_newer_and_older():
    import copy
    import json
    from pathlib import Path

    from earthquakes.ingestion import upsert, validated_batch
    from earthquakes.models import Earthquake

    features = json.loads(Path("tests/fixtures/usgs.json").read_text())["features"]
    rows, _, _ = validated_batch(features)
    upsert(rows)
    upsert(rows)

    assert Earthquake.objects.count() == 2

    corrected = copy.deepcopy(features[0])
    corrected["properties"].update(updated=1796260000000, mag=5.5)
    upsert(validated_batch([corrected])[0])
    upsert(rows)

    assert Earthquake.objects.get(source_id=corrected["id"]).magnitude == 5.5


@pytest.mark.django_db(transaction=True)
def test_window_rollback_and_commit():
    import json
    from datetime import timedelta
    from pathlib import Path
    from unittest.mock import patch

    from django.utils import timezone

    from earthquakes.ingestion import save_window, upsert
    from earthquakes.models import Earthquake, SyncRun, SyncState

    end = timezone.now()
    start = end - timedelta(days=1)
    state = SyncState.objects.create(history_start=start, completed_until=start)
    run = SyncRun.objects.create(range_start=start, range_end=end)
    features = json.loads(Path("tests/fixtures/usgs.json").read_text())["features"]

    def crash(rows):
        upsert(rows)
        raise RuntimeError("after data, before bookmark")

    with patch("earthquakes.ingestion.upsert", side_effect=crash):
        with pytest.raises(RuntimeError):
            save_window(state, run, start, end, features)
    state.refresh_from_db()
    run.refresh_from_db()

    assert Earthquake.objects.count() == 0
    assert state.completed_until == start
    assert run.windows == 0

    save_window(state, run, start, end, features)
    state.refresh_from_db()
    run.refresh_from_db()

    assert Earthquake.objects.count() == 2
    assert state.completed_until == end
    assert (run.windows, run.processed) == (1, 2)


def test_retry_after_parsing():
    from earthquakes.clients.usgs import retry_delay

    assert retry_delay("60") == 60
    assert retry_delay("-1") == 0
    assert retry_delay(None) is None
    assert retry_delay("not a date") is None
    assert retry_delay("Wed, 01 Jan 2020 00:00:00 GMT") == 0


def test_client_classifies_response_and_closes_session():
    from datetime import datetime, timezone
    from unittest.mock import patch

    from earthquakes.clients.usgs import RetryableSourceError, SourceError, USGSClient

    now = datetime.now(timezone.utc)
    with patch("earthquakes.clients.usgs.requests.Session") as session:
        response = session.return_value.get.return_value
        response.status_code, response.headers = 204, {}

        with USGSClient() as client:
            assert client.fetch(now, now) == []
            assert client.fetch(now, now) == []

            response.status_code = 429
            response.headers = {"Retry-After": "60"}
            with pytest.raises(RetryableSourceError) as caught:
                client.fetch(now, now)

            assert caught.value.retry_after == 60

            response.status_code = 400
            response.text = "Bad nodata. Usage details: query?limit=20000"

            with pytest.raises(SourceError):
                client.fetch(now, now)

        session.assert_called_once()
        session.return_value.close.assert_called_once()

        assert session.return_value.get.call_args.kwargs["timeout"] == (5, 30)


def test_dense_window_split_and_minimum_failure():
    from datetime import datetime, timedelta, timezone
    from unittest.mock import Mock

    from earthquakes.clients.usgs import SourceError, WindowTooLarge
    from earthquakes.ingestion import windows

    start = datetime.now(timezone.utc)
    end = start + timedelta(days=1)
    client = Mock()
    client.fetch.side_effect = [WindowTooLarge(), ["left"], ["right"]]
    result = list(windows(client, start, end))

    assert len(result) == 2
    assert result[0][0] == start
    assert result[0][1] == result[1][0]
    assert result[1][1] == end

    client.fetch.side_effect = WindowTooLarge()
    with pytest.raises(SourceError, match="minimum 1 ms"):
        list(windows(client, start, start + timedelta(milliseconds=1)))


@pytest.mark.django_db(transaction=True)
def test_sync_resumes_after_failed_second_day():
    import json
    from datetime import timedelta
    from pathlib import Path
    from unittest.mock import Mock

    from django.test import override_settings
    from django.utils import timezone

    from earthquakes.clients.usgs import RetryableSourceError
    from earthquakes.ingestion import sync
    from earthquakes.models import Earthquake, SyncRun, SyncState

    features = json.loads(Path("tests/fixtures/usgs.json").read_text())["features"]
    now = timezone.now()
    client = Mock()
    client.fetch.side_effect = [features, RetryableSourceError("outage")]

    with override_settings(IMPORT_DAYS=2, OVERLAP_DAYS=1):
        with pytest.raises(RetryableSourceError):
            sync(client, now)

        checkpoint = SyncState.objects.get().completed_until

        assert checkpoint == now - timedelta(days=1)
        assert SyncRun.objects.first().status == "failed"
        assert Earthquake.objects.count() == 2

        client.fetch.side_effect = None
        client.fetch.return_value = features

        assert sync(client, now)["status"] == "completed"
        assert client.fetch.call_args.args[0] == checkpoint
        assert SyncState.objects.get().last_success_at is not None
        assert Earthquake.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_competing_connection_skips_import():
    from unittest.mock import Mock

    import psycopg
    from django.db import connection
    from django.utils import timezone

    from earthquakes.ingestion import LOCK_ID, sync

    config = connection.settings_dict
    client = Mock()
    with psycopg.connect(
        dbname=config["NAME"],
        user=config["USER"],
        password=config["PASSWORD"],
        host=config["HOST"],
        port=config["PORT"] or 5432,
        autocommit=True,
    ) as other:
        other.execute("SELECT pg_advisory_lock(%s)", [LOCK_ID])

        assert sync(client, timezone.now())["status"] == "skipped"

    client.fetch.assert_not_called()


def test_sync_command_wiring_without_network():
    from io import StringIO
    from unittest.mock import patch

    from django.core.management import call_command

    output = StringIO()
    with patch("earthquakes.management.commands.sync_earthquakes.sync") as perform:
        perform.return_value = {"status": "completed", "processed": 2}
        call_command("sync_earthquakes", stdout=output)
        perform.assert_called_once_with()

    assert "completed" in output.getvalue()


def test_task_honors_minimum_retry_delay():
    from unittest.mock import patch

    from earthquakes.clients.usgs import RetryableSourceError
    from earthquakes.tasks import sync_earthquakes

    with patch("earthquakes.tasks.sync", side_effect=RetryableSourceError("429", 100)):
        with patch.object(sync_earthquakes, "retry", side_effect=RuntimeError("retry")) as retry:
            with pytest.raises(RuntimeError, match="retry"):
                sync_earthquakes.run()

            assert retry.call_args.kwargs["countdown"] >= 100


@pytest.mark.django_db
def test_output_fields_and_optional_nulls():
    from django.utils import timezone

    from earthquakes.models import Earthquake
    from earthquakes.serializers import EarthquakeSerializer

    now = timezone.now()
    row = Earthquake.objects.create(
        source_id="serialize-me",
        occurred_at=now,
        source_updated_at=now,
        longitude=0,
        latitude=0,
    )
    data = EarthquakeSerializer(row).data

    assert data["source_id"] == "serialize-me"
    assert data["magnitude"] is None
    assert "id" not in data
    assert len(data) == 9


@pytest.mark.django_db
def test_filter_validation_before_http():
    from django.http import QueryDict
    from rest_framework.exceptions import ValidationError

    from earthquakes.filters import apply_filters
    from earthquakes.models import Earthquake

    query = apply_filters(Earthquake.objects.all(), {"min_magnitude": "4"})

    assert "magnitude" in str(query.query)

    for raw in ("page_size=501", "min_magnitude=nan", "typo=1", "min_magnitude=4&min_magnitude=7"):
        with pytest.raises(ValidationError):
            apply_filters(Earthquake.objects.all(), QueryDict(raw))


@pytest.mark.django_db
def test_list_route_filters_cursor_and_read_only():
    """
    What are we testing here?

    The full HTTP -> validation -> SQL -> cursor -> serializer chain works
    on test rows,
    while the importer remains off the request path
    """

    from django.utils import timezone
    from rest_framework.test import APIClient

    from earthquakes.models import Earthquake

    now = timezone.now()
    for i in range(4):
        Earthquake.objects.create(
            source_id=f"page-{i}",
            occurred_at=now,
            source_updated_at=now,
            longitude=0,
            latitude=0,
            magnitude=i,
        )
    api = APIClient()
    first = api.get("/api/v1/earthquakes/?page_size=2")

    assert first.status_code == 200
    assert [row["source_id"] for row in first.data["results"]] == ["page-3", "page-2"]

    second = api.get(first.data["next"])

    assert [row["source_id"] for row in second.data["results"]] == ["page-1", "page-0"]
    assert len(api.get("/api/v1/earthquakes/?min_magnitude=3").data["results"]) == 1
    assert api.get("/api/v1/earthquakes/?page_size=501").status_code == 400
    assert api.post("/api/v1/earthquakes/", {}).status_code == 405


@pytest.mark.django_db
def test_missing_detail_and_write_rejection():
    from rest_framework.test import APIClient

    api = APIClient()

    assert api.get("/api/v1/earthquakes/missing/").status_code == 404
    assert api.patch("/api/v1/earthquakes/missing/", {}).status_code == 405


@pytest.mark.django_db
def test_status_before_any_import():
    from rest_framework.test import APIClient

    response = APIClient().get("/api/v1/sync-status/")

    assert response.status_code == 200
    assert response.data["status"] == "not_imported"
    assert response.data["stale"] is True
    assert response.data["latest_run"] is None


@pytest.mark.django_db
def test_readiness_reports_database_failure():
    from unittest.mock import patch

    from django.db import DatabaseError
    from rest_framework.test import APIClient

    api = APIClient()

    assert api.get("/health/").status_code == 200

    with patch("earthquakes.views.connection.cursor", side_effect=DatabaseError):
        assert api.get("/health/").status_code == 503


@pytest.mark.django_db
def test_timing_header_is_present_on_validation_errors():
    import re

    from rest_framework.test import APIClient

    response = APIClient().get("/api/v1/earthquakes/?page_size=501")

    assert response.status_code == 400
    assert re.fullmatch(r"\d+\.\d{2}ms", response["X-Response-Time"])
