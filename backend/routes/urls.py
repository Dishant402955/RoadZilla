from django.urls import path
from .views import health, route_request, route_geometry_request, weather_refresh

urlpatterns = [path("health/", health), path("routes/", route_request), path("routes/geometry/", route_geometry_request), path("weather/refresh/", weather_refresh)]
