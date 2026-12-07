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
