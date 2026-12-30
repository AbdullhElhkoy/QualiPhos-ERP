from django.urls import path

from pa import views

app_name = "pa"

urlpatterns = [
    path("pa/", views.home, name="pa_home"),
    path("pa/floor/", views.floor, name="pa_floor"),
    path("pa/loading/", views.loading, name="pa_loading"),
    path("pa/unloaded/", views.unloaded, name="pa_unloaded"),
    path("pa/receive/", views.receive, name="pa_receive"),
    path("pa/row/save/", views.row_save, name="pa_row_save"),
    path("pa/row/extra/", views.extra, name="pa_row_extra"),
    path("pa/row/commit/", views.commit, name="pa_commit"),
    path("pa/load/", views.load, name="pa_load"),
    path("pa/<slug:section>/history/", views.history, name="pa_history"),
    path("pa/<slug:section>/", views.section, name="pa_section"),
]
