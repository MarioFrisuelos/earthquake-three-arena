from rest_framework import serializers

from .models import Earthquake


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
