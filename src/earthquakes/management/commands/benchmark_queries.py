"""Run only in a dedicated benchmark database; never append fake USGS data."""

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from earthquakes.filters import apply_filters
from earthquakes.models import Earthquake


class Command(BaseCommand):
    help = (
        "Seed deterministic synthetic records in a dedicated benchmark DB and print SQL + EXPLAIN."
    )

    def add_arguments(self, parser):
        parser.add_argument("--rows", type=int, default=1000000)

    def handle(self, *args, **options):
        if not connection.settings_dict["NAME"].endswith("_benchmark"):
            raise CommandError(
                "Use POSTGRES_DB=quakes_benchmark. This command refuses the live database."
            )

        rows = options["rows"]

        if not 1000 <= rows <= 10000000:
            raise CommandError("--rows must be between 1000 and 10000000")

        call_command("migrate", interactive=False, verbosity=0)

        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE earthquakes_earthquake RESTART IDENTITY")
            cursor.execute(
                """INSERT INTO earthquakes_earthquake
                (source_id, occurred_at, source_updated_at, magnitude, place, longitude, latitude, depth_km, source_url)
                SELECT 'benchmark-' || i,
                    timestamptz '2026-01-01' + mod(i, 31536000) * interval '1 second',
                    timestamptz '2026-01-01', mod(i, 100) / 10.0,
                    'SYNTHETIC BENCHMARK', mod(i, 360) - 180, mod(i, 180) - 90, mod(i, 700), ''
                FROM generate_series(1, %s) AS i""",
                [rows],
            )
            cursor.execute("ANALYZE earthquakes_earthquake")
            cursor.execute("SELECT version()")
            self.stdout.write(cursor.fetchone()[0])

        self.stdout.write(f"Synthetic rows: {rows}; measured at {timezone.now().isoformat()}")

        queries = {
            "first_page": Earthquake.objects.order_by("-id")[:100],
            "deep_cursor": Earthquake.objects.filter(id__lt=rows // 2).order_by("-id")[:100],
            "selective_time": apply_filters(
                Earthquake.objects.all(),
                {
                    "occurred_after": (
                        datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
                        + timedelta(seconds=rows - 1000)
                    ).isoformat(),
                    "occurred_before": (
                        datetime(2026, 1, 1, tzinfo=dt_timezone.utc) + timedelta(seconds=rows)
                    ).isoformat(),
                    "min_magnitude": "8",
                },
            ).order_by("-id")[:100],
            "magnitude_page": Earthquake.objects.filter(magnitude__gte=9).order_by("-id")[:100],
        }

        for label, query in queries.items():
            sql, params = query.query.sql_with_params()
            self.stdout.write(f"\n--- {label} ---\nSQL: {sql}\nParameters: {params!r}\n")
            self.stdout.write(query.explain(analyze=True, buffers=True))
