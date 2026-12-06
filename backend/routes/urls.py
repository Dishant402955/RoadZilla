from django.urls import path
from .views import health, route_request

urlpatterns = [path("health/", health), path("routes/", route_request)]
