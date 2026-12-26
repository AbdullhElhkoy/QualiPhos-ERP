from django.urls import path

from gcc import sales_views, views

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
    path("gcc/<slug:plant_code>/sales/", sales_views.sales_home, name="sales_home"),
    path("gcc/<slug:plant_code>/sales/changes/seen/", sales_views.sales_changes_seen,
         name="sales_changes_seen"),
    path("gcc/<slug:plant_code>/sales/<slug:kind>/", sales_views.sales_list, name="sales_list"),
    path("gcc/<slug:plant_code>/sales/<slug:kind>/new/", sales_views.sales_new, name="sales_new"),
    path("gcc/<slug:plant_code>/sales/notice/<int:pk>/", sales_views.sales_view, name="sales_view"),
    path("gcc/<slug:plant_code>/sales/notice/<int:pk>/edit/", sales_views.sales_edit, name="sales_edit"),
    path("gcc/<slug:plant_code>/sales/notice/<int:pk>/print/", sales_views.sales_print, name="sales_print"),
    path("gcc/<slug:plant_code>/reports/", views.reports, name="reports"),
    path("gcc/<slug:plant_code>/reports/shifts.xlsx", views.reports_xlsx, name="reports_xlsx"),
    path("gcc/<slug:plant_code>/reports/shifts.pdf", views.reports_pdf, name="reports_pdf"),
]
