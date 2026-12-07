from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

LIMIT = 20000


class RetryableSourceError(Exception):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class SourceError(Exception):
    pass


class WindowTooLarge(Exception):
    pass


def retry_delay(value):
    if not value:
        return None
        
    try:
        return max(0, int(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()

            return max(0, int(seconds))
        except (ValueError, TypeError, OverflowError):
            return None


class USGSClient:
    url = "https://earthquake.usgs.gov/fdsnws/event/1/query"

    def __init__(self):
        self.session = requests.Session()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.session.close()

    def fetch(self, start, end):
        try:
            response = self.session.get(
                self.url,
                params={
                    "format": "geojson",
                    "starttime": start.isoformat(),
                    "endtime": end.isoformat(),
                    "orderby": "time-asc",
                    "limit": LIMIT,
                    "nodata": 204,
                },
                timeout=(5, 30),
                headers={"User-Agent": "Earthquake-Three-Arena/0.3.0"},
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise RetryableSourceError(type(exc).__name__) from exc
            
        if response.status_code == 429 or response.status_code >= 500:
            raise RetryableSourceError(
                f"USGS HTTP {response.status_code}",
                retry_delay(response.headers.get("Retry-After")),
            )
        
        # NOTE: USGS echoes the entire query (including limit=20000) in errors.
        
        # We must classify the error message itself, 
        # never the echoed request.
        error_message = ""
        if response.status_code == 400:
            error_message = response.text.split("Usage details", 1)[0].lower()

        if response.status_code == 400 and (
            "search limit" in error_message or "maximum number of events" in error_message
        ):
            raise WindowTooLarge()

        if response.status_code == 204:
            return []

        if response.status_code != 200:
            raise SourceError(f"USGS HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceError("USGS returned invalid JSON") from exc

        if (
            not isinstance(payload, dict)
            or payload.get("type") != "FeatureCollection"
            or not isinstance(payload.get("features"), list)
        ):
            raise SourceError("USGS returned an invalid FeatureCollection")

        if len(payload["features"]) >= LIMIT:
            raise WindowTooLarge()

        return payload["features"]
