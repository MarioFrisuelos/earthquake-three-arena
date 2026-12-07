import logging
import math
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from .clients.usgs import SourceError, WindowTooLarge
from .models import SyncRun, SyncState


logger = logging.getLogger(__name__)

LOCK_ID = 72914021

FIELDS = (
    "source_id",
    "occurred_at",
    "source_updated_at",
    "magnitude",
    "place",
    "longitude",
    "latitude",
    "depth_km",
    "source_url",
)

def number(value, optional=False):
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    return float(value)

def timestamp(value):
    return datetime.fromtimestamp(number(value) / 1000, tz=dt_timezone.utc)

def normalize(feature):
    """
    With this feature, we convert the USGS GeoJSON feature 
    into fields we can store inside the DB
    """
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise ValueError("expected a GeoJSON Feature")
        
    source_id = feature.get("id")

    if not isinstance(source_id, str) or not source_id.strip() or len(source_id) > 128:
        raise ValueError("invalid source ID")
    
    properties = feature["properties"]
    geometry = feature["geometry"]
    
    if geometry.get("type") != "Point":
        raise ValueError("expected Point geometry")

    longitude, latitude, depth = geometry["coordinates"]
    longitude = number(longitude)
    latitude = number(latitude)

    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError("coordinates out of range")

    place = properties.get("place") or ""
    url = properties.get("url") or ""

    if not isinstance(place, str) or not isinstance(url, str) or len(url) > 1000:
        raise ValueError("invalid place or URL")

    return {
        "source_id": source_id,
        "occurred_at": timestamp(properties["time"]),
        "source_updated_at": timestamp(properties["updated"]),
        "magnitude": number(properties.get("mag"), optional=True),
        "place": place,
        "longitude": longitude,
        "latitude": latitude,
        "depth_km": number(depth, optional=True),
        "source_url": url,
    }

def validated_batch(features):
    """
    Skip malformed records 
    and
    keep the newest version of each source ID
    """
    rows = {}
    rejected = 0
    sample = []

    for feature in features:
        try:
            row = normalize(feature)
        except (
            ValueError, 
            KeyError, 
            TypeError, 
            OverflowError, 
            OSError, 
            AttributeError
        ) as exc:
            rejected += 1
            if len(sample) < 5:
                sample.append(f"{type(exc).__name__}: {str(exc)[:150]}")
            continue

        previous = rows.get(row["source_id"])
        if previous is None or row["source_updated_at"] > previous["source_updated_at"]:
            rows[row["source_id"]] = row
    
    return list(rows.values()), rejected, sample


def upsert(rows):
    """
    Insert new source IDs; 
    update existing ones only when the source is newer.

    NOTE: Keep SQL here because a plain ORM bulk update would overwrite newer data
    NOTE: when an older response is replayed. FIELDS defines the parameter order.
    """
    sql = """
        INSERT INTO earthquakes_earthquake (
            source_id, occurred_at, source_updated_at, magnitude, place,
            longitude, latitude, depth_km, source_url
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source_id) DO UPDATE SET
            occurred_at = EXCLUDED.occurred_at,
            source_updated_at = EXCLUDED.source_updated_at,
            magnitude = EXCLUDED.magnitude,
            place = EXCLUDED.place,
            longitude = EXCLUDED.longitude,
            latitude = EXCLUDED.latitude,
            depth_km = EXCLUDED.depth_km,
            source_url = EXCLUDED.source_url
        WHERE EXCLUDED.source_updated_at > earthquakes_earthquake.source_updated_at
    """

    with connection.cursor() as cursor:
        for offset in range(0, len(rows), 1000):
            batch = rows[offset : offset + 1000]
            parameters = [tuple(row[field] for field in FIELDS) for row in batch]
            cursor.executemany(sql, parameters)


def windows(client, start, end):
    """
    Split dense windows recursively; 
    inclusive boundaries deduplicate safely
    """
    try:
        yield start, end, client.fetch(start, end)
    except WindowTooLarge:
        if end - start <= timedelta(milliseconds=1):
            raise SourceError("USGS cap reached at minimum 1 ms window; checkpoint preserved")

        midpoint = start + (end - start) / 2
        
        yield from windows(client, start, midpoint)
        yield from windows(client, midpoint, end)


def save_window(state, run, window_start, window_end, features):
    """
    Validate one response 
    and 
    commit its rows and progress together.
    """
    rows, rejected, sample = validated_batch(features)

    # NOTE: IMPORTANT! No HTTP inside this transaction.
    # A failure rolls back data AND progress.
    with transaction.atomic():
        upsert(rows)
        state.completed_until = max(state.completed_until, window_end)
        state.save(update_fields=["completed_until"])
        run.processed += len(rows)
        run.rejected += rejected
        run.windows += 1
        run.rejection_sample = (run.rejection_sample + sample)[:5]
        run.save()

    logger.info(
        "sync_run=%s window=%s..%s processed=%s rejected=%s",
        run.pk,
        window_start,
        window_end,
        len(rows),
        rejected,
    )

#   ===================================
##  Locked, resumable importer
#   ===================================

def sync(client=None, now=None):
    # A caller-supplied client remains caller-owned; 
    # each real import owns a reusable HTTP session, 
    # including when it fails or skips a held lock.
    now = now or timezone.now()
    if client is not None:
        return _sync(client, now)
    with USGSClient() as owned_client:
        return _sync(owned_client, now)


def _sync(client, now):
    """
    Hold one import lock, 
    resume the saved range, 
    and process daily windows.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_ID])
        if not cursor.fetchone()[0]:
            return {"status": "skipped", "reason": "another import holds the lock"}
    run = None

    try:
        # NOTE: With the lock held, a previously running entry can only be abandoned.
        SyncRun.objects.filter(status="running").update(
            status="interrupted",
            finished_at=now,
            error="Previous importer stopped before completion",
        )

        history_start = now - timedelta(days=settings.IMPORT_DAYS)

        state, _ = SyncState.objects.get_or_create(
            name="usgs",
            defaults={
                "history_start": history_start,
                "completed_until": history_start,
            },
        )

        start = state.completed_until

        if state.last_success_at is not None:
            start = max(state.history_start, start - timedelta(days=settings.OVERLAP_DAYS))

        run = SyncRun.objects.create(range_start=start, range_end=now)

        while start < now:
            end = min(start + timedelta(days=1), now)
            for window_start, window_end, features in windows(client, start, end):
                save_window(state, run, window_start, window_end, features)
            start = end

        state.last_success_at = timezone.now()
        state.save(update_fields=["last_success_at"])
        run.status = "completed"
        run.finished_at = timezone.now()
        run.save()

        return {
            "status": "completed",
            "run_id": run.pk,
            "processed": run.processed,
            "rejected": run.rejected,
        }
    except Exception as exc:
        if run is not None:
            run.status = "failed"
            run.error = f"{type(exc).__name__}: {exc}"[:1000]
            run.finished_at = timezone.now()
            run.save()
        
        raise
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK_ID])
