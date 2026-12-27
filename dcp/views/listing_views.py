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
    data = listing.build_all_plants(filters, request.user)
    return render(request, "dcp/listing.html", {
        "data": data,
        "filters": filters,
        "needs_cycle": bool(filters.get("number")) and not filters.get("cycle"),
        **listing.filter_choices(),
    })



@login_required(login_url="dcp:login")
def listing_xlsx(request):
    filters = listing.filters_from(request)
    data = listing.build_all_plants(filters, request.user)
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
    data = listing.build_all_plants(filters, request.user)
    return render(request, "dcp/listing_print.html", {"data": data, "filters": filters})

