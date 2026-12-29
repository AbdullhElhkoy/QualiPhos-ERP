from django.urls import path

from pa import views

app_name = "pa"

urlpatterns = [
    path("pa/", views.home, name="pa_home"),
    path("pa/<slug:section>/", views.section, name="pa_section"),
]
