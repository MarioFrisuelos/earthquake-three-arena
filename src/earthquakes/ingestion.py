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

"""
With this feature, we convert the USGS GeoJSON feature 
into fields we can store inside the DB
"""
def normalize(feature):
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
