from django.db import models


class Earthquake(models.Model):
    source_id = models.CharField(max_length=128, unique=True)
    occurred_at = models.DateTimeField(db_index=True)
    source_updated_at = models.DateTimeField()
    magnitude = models.FloatField(null=True, db_index=True)
    place = models.TextField(blank=True)
    longitude = models.FloatField()
    latitude = models.FloatField()
    depth_km = models.FloatField(null=True)
    source_url = models.URLField(max_length=1000, blank=True)


class SyncState(models.Model):
    name = models.CharField(max_length=32, primary_key=True, default="usgs")
    history_start = models.DateTimeField()
    completed_until = models.DateTimeField()
    last_success_at = models.DateTimeField(null=True)


class SyncRun(models.Model):
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, default="running")
    range_start = models.DateTimeField()
    range_end = models.DateTimeField()
    processed = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)
    windows = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    rejection_sample = models.JSONField(default=list)

    class Meta:
        ordering = ["-id"]
