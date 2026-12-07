from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Earthquake
from .selectors import earthquake_list, sync_snapshot
from .serializers import EarthquakeSerializer, SyncStatusSerializer


class EarthquakeList(generics.ListAPIView):
    queryset = Earthquake.objects.none()
    serializer_class = EarthquakeSerializer

    def get_queryset(self):
        return earthquake_list(self.request.query_params)

class EarthquakeDetail(generics.RetrieveAPIView):
    queryset = Earthquake.objects.all()
    serializer_class = EarthquakeSerializer
    lookup_field = "source_id"

@api_view(["GET"])
def sync_status(request):
    return Response(SyncStatusSerializer(sync_snapshot()).data)
