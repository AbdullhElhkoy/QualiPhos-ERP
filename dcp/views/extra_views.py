"""شاشات زيادة: نسخة كاملة من البيانات ينزّلها صاحب صلاحية النسخة الاحتياطية."""

import gzip
from io import StringIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _t
from django.views.decorators.http import require_POST

from auditlog import services as security
from auditlog.models import AuditEvent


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
    security.record(request, AuditEvent.KIND_BACKUP, "تنزيل نسخة كاملة (json.gz)")
    name = f"qualiphos_{timezone.localtime():%Y-%m-%d_%H%M}.json.gz"
    response = HttpResponse(
        gzip.compress(out.getvalue().encode("utf-8")), content_type="application/gzip"
    )
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    response["Cache-Control"] = "no-store"
    return response


@login_required(login_url="dcp:login")
@require_POST
def backup_excel(request):
    """باك أب إكسل: كل ملفات الإكسل اللي بتنزل لوحدها في ZIP واحد."""
    if not _can_backup(request.user):
        raise PermissionDenied
    from dcp.backup_excel import BackupExportFailed, build_zip

    try:
        content = build_zip(request.user)
    except BackupExportFailed as exc:
        messages.error(
            request,
            _t("الباك أب وقف — الملف اللي فشل: ") + f"{exc.name} ({exc.detail})",
        )
        return redirect("portal:backup_page")
    security.record(request, AuditEvent.KIND_BACKUP, "تنزيل باك أب إكسل (zip)")
    name = f"backup-excel-{timezone.localdate():%Y-%m-%d}.zip"
    response = HttpResponse(content, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    response["Cache-Control"] = "no-store"
    return response


@login_required(login_url="dcp:login")
def ton_story(request):
    """قصة الطن: كل اللي حصل لرقم طن من أول الإنتاج لحد المرتجع.

    رقم الطن بيتكرر بين الدورات، فالصفحة بتعرض كل النتائج. التحميل المتسجل
    بأرقام أو بالتات من غير ربط بالبجزة، ومرتجع العملاء، مش ظاهرين هنا.
    """
    from dcp.models import (
        Bag, DeliveryLine, LoadingLine, Preparation, SackGroup, WarehouseReturn,
    )

    number = (request.GET.get("ton") or "").strip()
    stories = []
    if number.isdecimal():
        bags = (
            Bag.objects.filter(number=int(number))
            .select_related("report", "cycle", "group")
            .order_by("report__date", "report__shift_no", "pk")
        )
        for bag in bags:
            stories.append({
                "bag": bag,
                "packing": SackGroup.objects.filter(source_bag=bag).order_by("opened_at"),
                "delivery": (
                    DeliveryLine.objects.filter(bag=bag).select_related("delivery")
                    | DeliveryLine.objects.filter(sack_group__source_bag=bag).select_related("delivery")
                ).order_by("delivery__delivered_at"),
                "preparation": Preparation.objects.filter(bag=bag).order_by("prepared_at"),
                "loading": LoadingLine.objects.filter(bag=bag).select_related("loading"),
                "returns": WarehouseReturn.objects.filter(bag=bag).order_by("returned_at"),
            })
    return render(request, "dcp/ton_story.html", {"number": number, "stories": stories})
