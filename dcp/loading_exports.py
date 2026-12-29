"""ملفات إكسل لأقسام التحميل الخمسة اللي ليها بيانات مسجلة.

قسم «التحميل» في البيانات المسجلة بيفتح ستة أقسام، وواحد بس منهم كان ليه
جدول. هنا بنبني صفوف الخمسة من نفس الجداول اللي شاشات الإدخال بتكتب فيها،
وبنصدّرها بنفس records_workbook المستخدم في باقي الشيتات.
"""

from decimal import Decimal

from django.utils import timezone

from dcp import exports
from dcp.models import trim_decimal


def _clock(moment):
    return timezone.localtime(moment).strftime("%H:%M") if moment else "—"


def _day(moment):
    return timezone.localtime(moment).strftime("%d/%m/%Y") if moment else "—"


def _tons(value):
    if value in (None, ""):
        return "—"
    return trim_decimal(Decimal(value))


def _person(user, fallback=""):
    if user is None:
        return fallback or "—"
    return user.get_full_name() or user.username or fallback or "—"


def _shift(report):
    if report is None:
        return "—"
    group = f"{report.shift_group}-" if report.shift_group else ""
    return f"{group}{report.shift_no}"


def export_rows(section):
    """(العنوان, الأعمدة, الصفوف) لقسم تحميل — كل التواريخ، من غير فلتر."""
    from dcp.models import ExportBagsLoading, Loading, LocalLoading

    if section in ("bags-export", "sacks-export"):
        kind = "bags_export" if section == "bags-export" else "sacks_export"
        title = "تحميل بجزات تصدير" if kind == "bags_export" else "تحميل شكاير تصدير"
        columns = (
            "التاريخ", "الوقت", "الإخطار", "PI", "عدد الحاويات",
            "Gross WT", "Net WT", "أخصائي الجودة", "كيميائي الوردية", "الوردية",
        )
        rows = []
        slips = (
            ExportBagsLoading.objects.filter(section=kind)
            .select_related("notification", "instalment", "report", "qc_chemist")
            .prefetch_related("containers")
            .order_by("date", "created_at")
        )
        for slip in slips:
            containers = list(slip.containers.all())
            gross = sum((row.gross_wt or Decimal("0") for row in containers), Decimal("0"))
            net = sum((row.net_wt or Decimal("0") for row in containers), Decimal("0"))
            rows.append([
                slip.date.strftime("%d/%m/%Y") if slip.date else "—",
                _clock(slip.created_at),
                slip.notification.number if slip.notification_id else "—",
                slip.instalment.pi if slip.instalment_id else "—",
                slip.containers_total,
                _tons(gross),
                _tons(net),
                slip.qc_specialist_name or _person(slip.qc_specialist),
                slip.qc_chemist_name or _person(slip.qc_chemist),
                _shift(slip.report),
            ])
        return title, columns, rows

    if section == "bulk-export":
        columns = (
            "التاريخ", "الوقت", "الإخطار", "PI", "عدد البجزات", "أرقام البجزات",
            "Gross WT", "Net WT", "ملاحظات", "الوردية",
        )
        rows = []
        loadings = (
            LocalLoading.objects.filter(section="bulk_export")
            .select_related("notification", "instalment", "report")
            .prefetch_related("rows")
            .order_by("date", "created_at")
        )
        for loading in loadings:
            lines = list(loading.rows.all())
            gross = sum((row.gross_wt or Decimal("0") for row in lines), Decimal("0"))
            net = sum((row.net_wt or Decimal("0") for row in lines), Decimal("0"))
            # أرقام البجزات مش على سطور القائمة، هي متسجلة على حركة التحميل
            # بنفس الوردية ونفس رقم الإخطار.
            record = None
            if loading.notification_id:
                record = (
                    Loading.objects.filter(
                        report=loading.report,
                        note__contains=f"إخطار {loading.notification.number}",
                    )
                    .prefetch_related("lines__bag")
                    .first()
                )
            bags = [line.bag.number for line in record.lines.all()] if record else []
            rows.append([
                loading.date.strftime("%d/%m/%Y") if loading.date else "—",
                _clock(loading.created_at),
                loading.notification.number if loading.notification_id else "—",
                loading.instalment.pi if loading.instalment_id else "—",
                len(bags) or "—",
                "+".join(str(number) for number in bags) if bags else "—",
                _tons(gross),
                _tons(net),
                loading.note or "—",
                _shift(loading.report),
            ])
        return "تحميل بالك تصدير", columns, rows

    if section in ("bags-local", "sacks-local"):
        kind = "bags_local" if section == "bags-local" else "sacks_local"
        title = "تحميل بجزات محلي" if kind == "bags_local" else "تحميل شكاير محلي"
        columns = (
            "التاريخ", "الوقت", "العميل", "العربية", "نوع التحميل", "الباتش",
            "الأرقام", "الكمية (طن)", "Gross WT", "Net WT", "ملاحظات", "الوردية",
            "اللي سجّلها",
        )
        rows = []
        loadings = (
            LocalLoading.objects.filter(section=kind)
            .select_related("customer", "report", "created_by")
            .prefetch_related("rows")
            .order_by("date", "created_at")
        )
        for loading in loadings:
            lines = list(loading.rows.all()) or [None]
            for line in lines:
                rows.append([
                    loading.date.strftime("%d/%m/%Y") if loading.date else "—",
                    _clock(loading.created_at),
                    loading.customer_name or (loading.customer.name if loading.customer_id else "—"),
                    loading.car_number or "—",
                    (line.loading_type if line and line.loading_type else "—"),
                    (line.batch if line and line.batch else "—"),
                    (line.numbers if line and line.numbers else "—"),
                    _tons(line.quantity) if line else "—",
                    _tons(line.gross_wt) if line else "—",
                    _tons(line.net_wt) if line else "—",
                    loading.note or "—",
                    _shift(loading.report),
                    _person(loading.created_by),
                ])
        return title, columns, rows

    raise KeyError(section)


def workbook(section):
    """ملف إكسل لقسم تحميل واحد."""
    title, columns, rows = export_rows(section)
    return exports.records_workbook(
        title, list(columns), rows,
        subtitle=f"{len(rows)} صف · تصدير {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
