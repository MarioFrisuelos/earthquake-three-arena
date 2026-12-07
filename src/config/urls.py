from django.urls import include, path

from earthquakes.views import health

urlpatterns = [
    path("health/", health),
    path("api/v1/", include("earthquakes.urls")),
]