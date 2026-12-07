from rest_framework import generics

from .models import Earthquake
from .selectors import earthquake_list
from .serializers import EarthquakeSerializer


class EarthquakeList(generics.ListAPIView):
    queryset = Earthquake.objects.none()
    serializer_class = EarthquakeSerializer

    def get_queryset(self):
        return earthquake_list(self.request.query_params)

class EarthquakeDetail(generics.RetrieveAPIView):
    queryset = Earthquake.objects.all()
    serializer_class = EarthquakeSerializer
    lookup_field = "source_id"