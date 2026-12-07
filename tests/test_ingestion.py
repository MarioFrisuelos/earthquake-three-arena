import copy
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import psycopg
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from earthquakes.clients.usgs import RetryableSourceError, SourceError, USGSClient, WindowTooLarge
from earthquakes.ingestion import LOCK_ID, sync, upsert
from earthquakes.models import Earthquake, SyncRun, SyncState
from earthquakes.tasks import sync_earthquakes

FEATURES = json.loads((Path(__file__).parent / "fixtures/usgs.json").read_text())["features"]


@override_settings(IMPORT_DAYS=2, OVERLAP_DAYS=1)
class IngestionTests(TransactionTestCase):
    def setUp(self):
        self.now = timezone.now()
        self.client = Mock()
        self.client.fetch.return_value = copy.deepcopy(FEATURES)

    def test_repeat_newer_and_older_versions(self):
        sync(self.client, self.now)
        sync(self.client, self.now)

        self.assertEqual(Earthquake.objects.count(), 2)

        corrected = copy.deepcopy(FEATURES[0])
        corrected["properties"].update(updated=1796260000000, mag=5.5)

        # A duplicate within the response must also retain the newer version.
        self.client.fetch.return_value = [corrected, FEATURES[0]]
        sync(self.client, self.now)

        self.client.fetch.return_value = FEATURES
        sync(self.client, self.now)

        self.assertEqual(Earthquake.objects.get(source_id=corrected["id"]).magnitude, 5.5)
        self.assertIsNone(Earthquake.objects.get(source_id=FEATURES[1]["id"]).magnitude)

    def test_partial_failure_resumes_history(self):
        self.client.fetch.side_effect = [FEATURES, RetryableSourceError("outage")]

        with self.assertRaises(RetryableSourceError):
            sync(self.client, self.now)

        checkpoint = SyncState.objects.get().completed_until

        self.assertEqual(checkpoint, self.now - timedelta(days=1))
        self.assertEqual(SyncRun.objects.first().status, "failed")
        self.client.fetch.side_effect = None

        sync(self.client, self.now)

        self.assertEqual(self.client.fetch.call_args.args[0], checkpoint)
        self.assertEqual(Earthquake.objects.count(), 2)

    def test_checkpoint_and_data_roll_back_together(self):
        def crash_after_write(rows):
            upsert(rows)
            raise RuntimeError("crash")

        with patch("earthquakes.ingestion.upsert", side_effect=crash_after_write):
            with self.assertRaises(RuntimeError):
                sync(self.client, self.now)

        self.assertEqual(Earthquake.objects.count(), 0)
        self.assertEqual(SyncState.objects.get().completed_until, self.now - timedelta(days=2))

    def test_invalid_records_counted_and_dense_windows_split(self):
        self.client.fetch.side_effect = [
            WindowTooLarge(),
            [FEATURES[0], {"bad": "record"}],
            [FEATURES[1]],
            [],
        ]

        result = sync(self.client, self.now)

        self.assertEqual(result["rejected"], 1)
        self.assertEqual(Earthquake.objects.count(), 2)
        self.assertEqual(SyncRun.objects.first().windows, 3)

    def test_another_connection_holds_lock(self):
        config = connection.settings_dict
        with psycopg.connect(
            dbname=config["NAME"],
            user=config["USER"],
            password=config["PASSWORD"],
            host=config["HOST"],
            port=config["PORT"] or 5432,
            autocommit=True,
        ) as other:
            other.execute("SELECT pg_advisory_lock(%s)", [LOCK_ID])
            self.assertEqual(sync(self.client, self.now)["status"], "skipped")

        self.client.fetch.assert_not_called()

    def test_abandoned_run_becomes_interrupted(self):
        abandoned = SyncRun.objects.create(range_start=self.now, range_end=self.now)
        sync(self.client, self.now)
        abandoned.refresh_from_db()

        self.assertEqual(abandoned.status, "interrupted")

    @patch(
        "earthquakes.tasks.sync", side_effect=RetryableSourceError("rate limit", retry_after=100)
    )
    def test_celery_honours_retry_after(self, mocked):
        with patch.object(sync_earthquakes, "retry", side_effect=RuntimeError("retry")) as retry:
            with self.assertRaises(RuntimeError):
                sync_earthquakes.run()
            self.assertGreaterEqual(retry.call_args.kwargs["countdown"], 100)


class ClientTests(TransactionTestCase):
    @patch("earthquakes.clients.usgs.requests.Session.get")
    def test_empty_response_and_error_echo_not_misclassified(self, get):
        now = timezone.now()
        response = get.return_value
        response.status_code, response.headers = 204, {}

        self.assertEqual(USGSClient().fetch(now, now), [])
        self.assertEqual(get.call_args.kwargs["params"]["nodata"], 204)

        response.status_code = 400
        response.text = "Bad nodata value. Usage details: query?limit=20000"
        with self.assertRaises(SourceError):
            USGSClient().fetch(now, now)

        response.text = "20001 matching events exceeds search limit of 20000. Usage details..."
        with self.assertRaises(WindowTooLarge):
            USGSClient().fetch(now, now)

    @patch("earthquakes.clients.usgs.requests.Session.get")
    def test_http_error_and_payload_validation(self, get):
        now = timezone.now()

        response = get.return_value
        response.status_code, response.headers = 429, {"Retry-After": "60"}
        with self.assertRaises(RetryableSourceError) as caught:
            USGSClient().fetch(now, now)

        self.assertEqual(caught.exception.retry_after, 60)

        response.status_code = 200
        response.json.return_value = {"features": []}
        with self.assertRaises(SourceError):
            USGSClient().fetch(now, now)

        response.json.side_effect = ValueError("bad JSON")
        with self.assertRaises(SourceError):
            USGSClient().fetch(now, now)
