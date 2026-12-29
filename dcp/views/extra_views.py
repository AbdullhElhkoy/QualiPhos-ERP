"""شاشات زيادة: نسخة كاملة من البيانات ينزّلها صاحب صلاحية النسخة الاحتياطية."""

import gzip
from io import StringIO

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST


def _can_backup(user):
    """النسخة الكاملة لصاحب صلاحية «نسخة احتياطية» — أي حساب، مش الأدمن بس.

    مفيش أي فحص دور هنا: اللي الصلاحية متفتحالة في فورم المستخدم بيدخل،
    واللي متقفلة عنه بياخد 403.
    """
    return bool(user.is_authenticated and user.can("admin.backup", "view"))


@login_required(login_url="dcp:login")
def backup_page(request):
    if not _can_backup(request.user):
        raise PermissionDenied
    return render(request, "dcp/backup.html")


@login_required(login_url="dcp:login")
@require_POST
def backup_download(request):
    if not _can_backup(request.user):
        raise PermissionDenied
    out = StringIO()
    call_command(
        "dumpdata",
        use_base_manager=True,
        exclude=["contenttypes", "auth.permission", "sessions"],
        stdout=out,
    )
    name = f"qualiphos_{timezone.localtime():%Y-%m-%d_%H%M}.json.gz"
    response = HttpResponse(
        gzip.compress(out.getvalue().encode("utf-8")), content_type="application/gzip"
    )
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    response["Cache-Control"] = "no-store"
    return response
