from rest_framework import serializers

from .models import Earthquake, SyncRun


class EarthquakeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Earthquake
        fields = [
            "source_id",
            "occurred_at",
            "source_updated_at",
            "magnitude",
            "place",
            "longitude",
            "latitude",
            "depth_km",
            "source_url",
        ]


class SyncRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncRun
        fields = "__all__"


class SyncStatusSerializer(serializers.Serializer):
    status = serializers.CharField()
    stale = serializers.BooleanField()
    last_success_at = serializers.DateTimeField(allow_null=True)
    history_start = serializers.DateTimeField(allow_null=True)
    completed_until = serializers.DateTimeField(allow_null=True)
    latest_run = SyncRunSerializer(allow_null=True)
