from django.db import DatabaseError, connection
from django.http import JsonResponse
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .filters import EarthquakeFilters
from .models import Earthquake
from .selectors import earthquake_list, sync_snapshot
from .serializers import EarthquakeSerializer, SyncStatusSerializer


@extend_schema(
    parameters=[EarthquakeFilters],
    description=(
        "Filter with inclusive date/magnitude bounds. Follow next/previous URLs. "
        "Order is newest stored ID first; no total count is computed. "
        "Unknown or repeated parameters, non-finite numbers and reversed bounds return 400. "
        "Cursors are not snapshots across corrections."
    ),
    responses={
        200: EarthquakeSerializer(many=True),
        400: OpenApiResponse(description="Invalid filters"),
        404: OpenApiResponse(description="Invalid cursor"),
    },
)
class EarthquakeList(generics.ListAPIView):
    queryset = Earthquake.objects.none()
    serializer_class = EarthquakeSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Earthquake.objects.none()
        return earthquake_list(self.request.query_params)


@extend_schema(
    parameters=[OpenApiParameter("source_id", str, OpenApiParameter.PATH)],
    responses={200: EarthquakeSerializer, 404: OpenApiResponse(description="Not found")},
)
class EarthquakeDetail(generics.RetrieveAPIView):
    queryset = Earthquake.objects.all()
    serializer_class = EarthquakeSerializer
    lookup_field = "source_id"


@extend_schema(responses=SyncStatusSerializer)
@api_view(["GET"])
def sync_status(request):
    return Response(SyncStatusSerializer(sync_snapshot()).data)


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)

    return JsonResponse({"status": "ready", "database": "ok"})
