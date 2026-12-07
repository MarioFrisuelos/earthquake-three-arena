from django.urls import path

from .views import EarthquakeDetail, EarthquakeList, sync_status

urlpatterns = [
    path("earthquakes/", EarthquakeList.as_view()),
    path("earthquakes/<str:source_id>/", EarthquakeDetail.as_view()),
    path("sync-status/", sync_status),
]
