from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from earthquakes.clients.usgs import USGSClient
from earthquakes.ingestion import sync
from earthquakes.models import Earthquake, SyncRun, SyncState


class ContractTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_schema_matches_public_read_contract(self):
        response = self.api.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")

        self.assertEqual(response.status_code, 200)

        schema = response.data
        paths = schema["paths"]
        endpoint = paths["/api/v1/earthquakes/"]

        self.assertEqual(set(endpoint), {"get"})

        params = {param["name"]: param for param in endpoint["get"]["parameters"]}

        self.assertTrue(
            {
                "occurred_after",
                "occurred_before",
                "min_magnitude",
                "max_magnitude",
                "cursor",
                "page_size",
            }.issubset(params)
        )
        self.assertEqual(params["page_size"]["schema"]["maximum"], 500)
        self.assertIn("400", endpoint["get"]["responses"])
        self.assertIn("404", endpoint["get"]["responses"])
        self.assertIn("/api/v1/earthquakes/{source_id}/", paths)
        self.assertIn("/api/v1/sync-status/", paths)
        self.assertEqual(self.api.get("/api/docs/").status_code, 200)

    def test_repeated_filters_are_rejected_including_pagination(self):
        for query in (
            "min_magnitude=4&min_magnitude=7",
            "page_size=1&page_size=500",
            "cursor=a&cursor=b",
            "format=json&format=json",
        ):
            with self.subTest(query=query):
                response = self.api.get(f"/api/v1/earthquakes/?{query}")

                self.assertEqual(response.status_code, 400)
                self.assertRegex(response["X-Response-Time"], r"^\d+\.\d{2}ms$")

    def test_page_fetch_is_bounded_without_count_query(self):
        now = timezone.now()
        Earthquake.objects.bulk_create(
            [
                Earthquake(
                    source_id=f"test-{i}",
                    occurred_at=now,
                    source_updated_at=now,
                    longitude=0,
                    latitude=0,
                )
                for i in range(5)
            ]
        )
        with CaptureQueriesContext(connection) as queries:
            response = self.api.get("/api/v1/earthquakes/?page_size=2")

        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])
        self.assertEqual(len(queries), 1)
        self.assertIn("LIMIT 3", queries[0]["sql"])
        self.assertNotIn("COUNT(", queries[0]["sql"].upper())

    @override_settings(SYNC_INTERVAL_SECONDS=3600)
    def test_status_preserves_run_and_freshness_after_selector_extraction(self):
        now = timezone.now()
        state = SyncState.objects.create(
            history_start=now - timedelta(days=90), completed_until=now, last_success_at=now
        )
        run = SyncRun.objects.create(
            range_start=state.history_start,
            range_end=now,
            status="completed",
            processed=8,
            rejected=1,
        )
        response = self.api.get("/api/v1/sync-status/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["stale"])
        self.assertEqual(response.data["latest_run"]["id"], run.pk)
        self.assertEqual(response.data["latest_run"]["processed"], 8)

        state.last_success_at = now - timedelta(hours=3)
        state.save()

        self.assertTrue(self.api.get("/api/v1/sync-status/").data["stale"])


class HTTPSessionTests(SimpleTestCase):
    @patch("earthquakes.clients.usgs.requests.Session")
    def test_session_is_reused_across_windows_and_closed(self, session):
        session.return_value.get.return_value.status_code = 204
        now = timezone.now()

        with USGSClient() as client:
            self.assertEqual(client.fetch(now - timedelta(days=2), now - timedelta(days=1)), [])
            self.assertEqual(client.fetch(now - timedelta(days=1), now), [])

        self.assertEqual(session.call_count, 1)
        self.assertEqual(session.return_value.get.call_count, 2)
        session.return_value.close.assert_called_once()

    @patch("earthquakes.ingestion._sync")
    @patch("earthquakes.clients.usgs.requests.Session")
    def test_owned_session_closes_on_success_skip_and_failure(self, session, perform):
        for status in ("completed", "skipped"):
            with self.subTest(status=status):
                session.return_value.close.reset_mock()
                perform.return_value = {"status": status}

                self.assertEqual(sync()["status"], status)

                session.return_value.close.assert_called_once()

        session.return_value.close.reset_mock()
        perform.side_effect = RuntimeError("source failed")

        with self.assertRaises(RuntimeError):
            sync()
        session.return_value.close.assert_called_once()
