import math

from rest_framework import serializers


class EarthquakeFilters(serializers.Serializer):
    occurred_after = serializers.DateTimeField(required=False)
    occurred_before = serializers.DateTimeField(required=False)
    min_magnitude = serializers.FloatField(required=False)
    max_magnitude = serializers.FloatField(required=False)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=500)
    cursor = serializers.CharField(required=False)
    format = serializers.ChoiceField(choices=["json", "api"], required=False)

    def validate(self, values):
        if hasattr(self.initial_data, "getlist"):
            repeated = {}
            for key in self.initial_data:
                if len(self.initial_data.getlist(key)) > 1:
                    repeated[key] = "Supply this parameter once"
            if repeated:
                raise serializers.ValidationError(repeated)
        
        unknown = set(self.initial_data) - set(self.fields)

        if unknown:
            raise serializers.ValidationError(
                {key: "Unknown query parameter" for key in sorted(unknown)}
            )
        
        for field in ("min_magnitude", "max_magnitude"):
            if field in values and not math.isfinite(values[field]):
                raise serializers.ValidationError({field: "Must be finite"})

        for low, high in (
            ("occurred_after", "occurred_before"),
            ("min_magnitude", "max_magnitude"),
        ):
            if low in values and high in values and values[low] > values[high]:
                raise serializers.ValidationError({high: f"Must be greater than or equal to {low}"})
                
        return values


def apply_filters(queryset, params):
    serializer = EarthquakeFilters(data=params)
    serializer.is_valid(raise_exception=True)
    mapping = {
        "occurred_after": "occurred_at__gte",
        "occurred_before": "occurred_at__lte",
        "min_magnitude": "magnitude__gte",
        "max_magnitude": "magnitude__lte",
    }

    # Translate public query parameter names into Django ORM lookups.
    filters = {}
    for parameter, lookup in mapping.items():
        if parameter in serializer.validated_data:
            filters[lookup] = serializer.validated_data[parameter]

    return queryset.filter(**filters)
