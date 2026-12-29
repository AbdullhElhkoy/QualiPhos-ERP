from django.urls import path

from dcp import views as dcp_views
from dcp.views import extra_views, listing_views

from portal import views

app_name = "portal"

urlpatterns = [
    path("", views.chooser, name="chooser"),
    # شاشات DCP زي ما هي، بس مكانها بقى ورا كارت DCP.
    path("dcp/", dcp_views.home, name="dcp_home"),
    path("search/", listing_views.search_view, name="search"),
    # النسخة الكاملة: الأدمن بس
    path("backup/", extra_views.backup_page, name="backup_page"),
    path("backup/download/", extra_views.backup_download, name="backup_download"),
    path("backup/excel/", extra_views.backup_excel, name="backup_excel"),
    # قصة الطن: رقم الطن من الإنتاج لحد المرتجع
    path("ton/", extra_views.ton_story, name="ton_story"),
    # متابعة طلبيات التصدير — المسار هنا لأن dcp/urls.py مش بيتلمس.
    path("orders/", dcp_views.export_orders, name="export_orders"),
    # صفحة الطلبية: بجزاتها وتواريخها
    path("orders/order/<int:instalment_id>/", dcp_views.export_order_detail, name="export_order_detail"),
    # كل مربع حالة بيفتح صفحته: /orders/<state>/
    path("orders/<str:state>/", dcp_views.export_orders_state, name="export_orders_state"),
    # تصدير جداول الأرصدة والطلبيات، وتفصيل قسم من الأرصدة.
    path("stock/export/<slug:table>/<slug:fmt>/", dcp_views.stock_export, name="stock_export"),
    path("stock/<slug:section>/", dcp_views.stock_section, name="stock_section"),
    path("stock/<slug:section>/<str:key>/", dcp_views.stock_detail, name="stock_detail"),
    # حذف إخطار عميل محلي — المسار هنا لأن dcp/urls.py مش بيتلمس.
    path(
        "sales/local/<int:pk>/delete/",
        dcp_views.sales_local_delete,
        name="sales_local_delete",
    ),
]
