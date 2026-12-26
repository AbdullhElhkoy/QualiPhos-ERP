from django.urls import path

from gcc import views

app_name = "gcc"

urlpatterns = [
    path("gcc/choose/", views.choose, name="choose"),
    path("gcc/users/", views.users, name="users"),
    path("gcc/<slug:plant_code>/", views.home, name="home"),
    path("gcc/<slug:plant_code>/shift/", views.shift, name="shift"),
    path("gcc/<slug:plant_code>/production/", views.production, name="production"),
    path("gcc/<slug:plant_code>/delivery/", views.delivery, name="delivery"),
    path("gcc/<slug:plant_code>/packing/", views.packing, name="packing"),
    path("gcc/<slug:plant_code>/preparation/", views.preparation, name="preparation"),
    path("gcc/<slug:plant_code>/loading/", views.loading, name="loading"),
    path("gcc/<slug:plant_code>/returns/store/", views.returns_store, name="returns_store"),
    path("gcc/<slug:plant_code>/returns/customer/", views.returns_customer, name="returns_customer"),
    path("gcc/<slug:plant_code>/reports/", views.reports, name="reports"),
    path("gcc/<slug:plant_code>/reports/shifts.xlsx", views.reports_xlsx, name="reports_xlsx"),
    path("gcc/<slug:plant_code>/reports/shifts.pdf", views.reports_pdf, name="reports_pdf"),
]
