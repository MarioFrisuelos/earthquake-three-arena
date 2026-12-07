from datetime import timedelta
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from earthquakes.models import Earthquake


class APITests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.now = timezone.now()
        for i in range(6):
            self.create(f"test-{i}", magnitude=i)

    def create(self, source_id, magnitude=4):
        return Earthquake.objects.create(
            source_id=source_id,
            magnitude=magnitude,
            occurred_at=self.now,
            source_updated_at=self.now,
            longitude=0,
            latitude=0,
        )

    def test_filters_detail_and_write_rejection(self):
        response = self.api.get("/api/v1/earthquakes/", {"min_magnitude": 4})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertEqual(self.api.get("/api/v1/earthquakes/test-1/").status_code, 200)
        self.assertEqual(self.api.get("/api/v1/earthquakes/missing/").status_code, 404)
        self.assertEqual(self.api.post("/api/v1/earthquakes/", {}).status_code, 405)

    def test_cursor_no_duplicates_after_insert(self):
        first = self.api.get("/api/v1/earthquakes/?page_size=2").data
        self.create("new-arrival")
        ids = [row["source_id"] for row in first["results"]]
        link = first["next"]
        while link:
            page = self.api.get(link).data
            ids.extend(row["source_id"] for row in page["results"])
            link = page["next"]

        self.assertEqual(len(ids), 6)
        self.assertEqual(len(set(ids)), 6)

    def test_reject_invalid_parameters(self):
        for params in (
            {"page_size": "501"},
            {"page_size": "zero"},
            {"min_magnitude": "nan"},
            {"min_magnitude": "7", "max_magnitude": "2"},
            {"typo": "1"},
            {"occurred_after": "bad"},
            {"cursor": "invalid"},
            {
                "occurred_after": self.now.isoformat(),
                "occurred_before": (self.now - timedelta(days=1)).isoformat(),
            },
        ):
            with self.subTest(params=params):
                self.assertIn(self.api.get("/api/v1/earthquakes/", params).status_code, (400, 404))

    def test_status_stale_without_import_and_ready_database(self):
        self.assertTrue(self.api.get("/api/v1/sync-status/").data["stale"])
        self.assertEqual(self.api.get("/health/").status_code, 200)
        with patch("earthquakes.views.connection.cursor", side_effect=DatabaseError):
            self.assertEqual(self.api.get("/health/").status_code, 503)
