from django.urls import path
from dashboard.views import dashboard, usage_api

urlpatterns = [path("", dashboard, name="dashboard"), path("api/usage/", usage_api, name="usage-api")]
