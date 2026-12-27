from django.urls import path

from dcp import views as dcp_views
from dcp.views import listing_views

from portal import views

app_name = "portal"

urlpatterns = [
    path("", views.chooser, name="chooser"),
    # شاشات DCP زي ما هي، بس مكانها بقى ورا كارت DCP.
    path("dcp/", dcp_views.home, name="dcp_home"),
    path("search/", listing_views.search_view, name="search"),
]
