import logging
import math
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone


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
