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