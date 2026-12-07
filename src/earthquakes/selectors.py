from django.conf import settings
from django.utils import timezone

from .filters import apply_filters
from .models import Earthquake, SyncRun, SyncState

# NOTE: Read queries shared by the HTTP layer and other callers


def earthquake_list(params):
    return apply_filters(Earthquake.objects.all(), params)


def sync_snapshot():
    state = SyncState.objects.filter(pk="usgs").first()
    latest = SyncRun.objects.first()
    last_success = state.last_success_at if state else None
    stale = (
        last_success is None
        or (timezone.now() - last_success).total_seconds() > 2 * settings.SYNC_INTERVAL_SECONDS
    )

    return {
        "status": latest.status if latest else "not_imported",
        "stale": stale,
        "last_success_at": last_success,
        "history_start": state.history_start if state else None,
        "completed_until": state.completed_until if state else None,
        "latest_run": latest,
    }
