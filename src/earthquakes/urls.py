from django.urls import path

from .views import EarthquakeDetail, EarthquakeList

urlpatterns = [
    path("earthquakes/", EarthquakeList.as_view()),
    path("earthquakes/<str:source_id>/", EarthquakeDetail.as_view()),
]
