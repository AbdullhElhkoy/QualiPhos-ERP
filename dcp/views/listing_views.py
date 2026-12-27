"""listing_views: moved verbatim out of dcp/views.py."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from dcp import listing
from dcp.exports import listing_workbook


@login_required(login_url="dcp:login")
def listing_view(request):
    """البيانات المسجلة — قايمة مسطحة بشكل شيت المستخدم، للعرض بس."""
    filters = listing.filters_from(request)
    data = listing.build(filters)
    return render(request, "dcp/listing.html", {
        "data": data,
        "filters": filters,
        "needs_cycle": bool(filters.get("number")) and not filters.get("cycle"),
        **listing.filter_choices(),
    })



def _listing_data(request, filters):
    """«البيانات المسجلة» بتاعة المصنع لوحده، و«البحث» هو اللي بيجمع المصانع."""
    if request.GET.get("all"):
        return listing.build_all_plants(filters, request.user)
    return listing.build(filters)


@login_required(login_url="dcp:login")
def search_view(request):
    """البحث: كل المصانع اللي المستخدم يقدر يدخلها في نتيجة واحدة، بعمود المصنع."""
    filters = listing.filters_from(request)
    data = listing.build_all_plants(filters, request.user)
    return render(request, "dcp/listing.html", {
        "data": data,
        "filters": filters,
        "is_search": True,
        "needs_cycle": False,
        **listing.filter_choices(),
    })


@login_required(login_url="dcp:login")
def listing_xlsx(request):
    filters = listing.filters_from(request)
    data = _listing_data(request, filters)
    content = listing_workbook(data, filters)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="dcp-listing.xlsx"'
    return response



@login_required(login_url="dcp:login")
def listing_print(request):
    filters = listing.filters_from(request)
    data = _listing_data(request, filters)
    return render(request, "dcp/listing_print.html", {"data": data, "filters": filters})

