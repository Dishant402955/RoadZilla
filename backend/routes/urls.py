from django.urls import path
from .views import health, route_request, route_geometry_request, weather_refresh, route_stream

urlpatterns = [path("health/", health), path("routes/", route_request), path("routes/geometry/", route_geometry_request), path("routes/stream/", route_stream), path("weather/refresh/", weather_refresh)]
