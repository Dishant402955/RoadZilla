from django.urls import path
from .views import health, route_request, weather_refresh

urlpatterns = [path("health/", health), path("routes/", route_request), path("weather/refresh/", weather_refresh)]
