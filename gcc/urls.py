from django.urls import path

from gcc import views

app_name = "gcc"

urlpatterns = [
    path("gcc/choose/", views.choose, name="choose"),
    path("gcc/<slug:plant_code>/", views.home, name="home"),
    path("gcc/<slug:plant_code>/shift/", views.shift, name="shift"),
    path("gcc/<slug:plant_code>/production/", views.production, name="production"),
]
