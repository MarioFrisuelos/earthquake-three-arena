from django.urls import path

from .views import EarthquakeList

urlpatterns = [
    path("earthquakes/", EarthquakeList.as_view()),
]