import random

from celery import shared_task

from .clients.usgs import RetryableSourceError
from .ingestion import sync


@shared_task(bind=True, name="earthquakes.sync", max_retries=5)
def sync_earthquakes(self):
    try:
        return sync()
    except RetryableSourceError as exc:
        # Wait longer after each failure, adding a small random delay.
        backoff = min(300, 5 * 2**self.request.retries)
        jitter = random.uniform(0, 5)
        delay = max(backoff + jitter, exc.retry_after or 0)
        raise self.retry(exc=exc, countdown=delay)
