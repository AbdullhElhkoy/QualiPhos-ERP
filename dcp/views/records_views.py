"""records_views: moved verbatim out of dcp/views.py."""

from datetime import date
from urllib.parse import urlencode
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t, gettext_lazy as _l
from dcp import pdf, rotation
from dcp import exports
from dcp.models import CustomerReturn, Delivery, ExportBagsLoading, Preparation, SackGroup, WarehouseReturn, PREPARATION_SECTIONS, SHIFT_CHOICES, Bag, DcpReport, trim_decimal
from .common_views import _day_shift, _as_date
from .production_views import _classify_rows
from .loading_views import LOADING_SECTION_LIST


RECORD_FILTER_VIEWS = [
    ("all", _l("كل البيانات")),
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
    ("current", _l("الشيفت الحالي")),
    ("day", _l("اليوم كله")),
]



def _records_filter(request):
    """اختيار العرض اللي جاي من الفلتر، والافتراضي كل البيانات المسجلة."""
    today = timezone.localdate()
    now_shift = rotation.shift_at(timezone.now())

    view = (request.GET.get("view") or "all").strip()
    if view not in dict(RECORD_FILTER_VIEWS):
        view = "all"

    def _as_date(name, default):
        raw = (request.GET.get(name) or "").strip()
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return default

    day_value = _as_date("date", today)
    date_from = _as_date("from", today)
    date_to = _as_date("to", today)
    if date_to < date_from:
        date_from, date_to = date_to, date_from

    use_range = (request.GET.get("range") or "").strip() in ("1", "on", "true")

    if view == "all" and not use_range:
        params = {"view": "all"}
        matches = Q()
        mode = "all"
        label = _t("كل البيانات المسجلة")
    elif use_range:
        params = {"view": view, "range": "1",
                  "from": date_from.isoformat(), "to": date_to.isoformat()}
        matches = Q(report__date__gte=date_from, report__date__lte=date_to)
        mode = "range"
        label = _t("من") + f" {date_from:%d/%m/%Y} " + _t("إلى") + f" {date_to:%d/%m/%Y}"
    elif view == "current":
        day_value = now_shift["date"]
        params = {"view": "current", "date": day_value.isoformat()}
        matches = Q(report__date=day_value, report__shift_no=now_shift["slot"],
                    report__shift_group=now_shift["group"])
        mode = "shift"
        label = (f"{now_shift['group']}-{now_shift['slot']} · {day_value:%d/%m/%Y} · "
                 + _t("الشيفت الحالي"))
    elif view == "day":
        params = {"view": "day", "date": day_value.isoformat()}
        matches = Q(report__date=day_value)
        mode = "day"
        label = f"{day_value:%d/%m/%Y} · " + _t("اليوم كله")
    else:  # A / B / C / D — مجموعة الوردية في اليوم المختار
        params = {"view": view, "date": day_value.isoformat()}
        matches = Q(report__date=day_value, report__shift_group=view)
        mode = "shift"
        label = f"{view} · {day_value:%d/%m/%Y}"

    return {
        "view": view,
        "mode": mode,
        "date": day_value,
        "from": date_from,
        "to": date_to,
        "range_on": use_range,
        "group": view if view in ("A", "B", "C", "D") else "",
        "matches": matches,
        "qs": urlencode(params),
        "label": label,
        "today": today,
    }



RECORD_SECTION_LIST = [
    ("production", "إنتاج البجزات"),
    ("sacks", "تعبئة الشكاير"),
    ("delivery", "التسليم للمخزن"),
    ("return-store", "مرتجع من المخزن"),
    ("return-customers", "مرتجع من العملاء"),
    ("preparation", "التجهيز"),
    ("loading", "التحميل"),
]



def _clock(moment):
    """وقت الحركة في جداول البيانات المسجلة — 24 ساعة عشان يبان كامل على الموبايل."""
    return timezone.localtime(moment).strftime("%H:%M") if moment else "—"



RECORD_TAIL_COLUMNS = ["الوردية", "اليوم", "الوقت"]



def _record_tail(when, report):
    """آخر تلات خانات في كل صف: الوردية، اليوم، والوقت آخر حاجة خالص."""
    shift = report.code if report is not None else "—"
    if report is not None and report.date:
        day = report.date.strftime("%d/%m/%Y")
    elif when:
        day = timezone.localtime(when).strftime("%d/%m/%Y")
    else:
        day = "—"
    return [shift, day, _clock(when)]



def _records_rows(section, flt):
    """صفوف القسم المسجلة حسب الفلتر: (العناوين، الصفوف، ملاحظة الفاضي).

    كل صف: [#، بيانات القسم…] وبعده الوردية واليوم، والوقت آخر عمود خالص.
    الوردية واليوم بيظهروا في كل العروض — حتى لو الفلتر يوم كامل أو فترة أيام.
    """

    if section == "production":
        from dcp import items as item_tools

        # عناصر التحليل المضافة: عمود لكل عنصر شغال بعد التصنيف
        item_columns = item_tools.column_headers()
        columns = ["#", _t("رقم البجزة"), _t("رقم C"), _t("السايلو"), _t("الوزن (طن)"), _t("التصنيف")] + item_columns
        rows = []
        bags = list(
            Bag.objects.filter(flt["matches"]).select_related("cycle", "report", "group")
            .order_by("-report__date", "-number", "-pk"))
        sample_map, bag_map = item_tools.sheet_maps(bags)
        for index, bag in enumerate(bags, 1):
            rows.append([
                index,
                bag.number,
                bag.cycle.number if bag.cycle_id else "—",
                bag.silo or "—",
                trim_decimal(Decimal(bag.weight_kg or 0) / Decimal("1000")),
                bag.classification or "—",
            ] + item_tools.sheet_cells(bag, sample_map, bag_map)
              + _record_tail(bag.created_at, bag.report))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش بجزات مسجلة في الوردية دي.")

    if section == "sacks":
        columns = ["#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"),
                   _t("الوزن (طن)"), _t("باتش التعبئة"), _t("التصنيف")]
        rows = []
        groups = SackGroup.objects.filter(flt["matches"]).select_related(
            "source_bag", "source_bag__cycle", "report").order_by("-opened_at", "-pk")
        for index, group in enumerate(groups, 1):
            source = group.source_bag
            rows.append([
                index,
                source.number if source else "—",
                source.silo if source else "—",
                source.cycle.number if source and source.cycle_id else "—",
                trim_decimal(
                    Decimal(group.sacks_count or 0) * Decimal(group.weight_per_sack_kg or 0)
                    / Decimal("1000")
                ),
                group.packing_batch or "—",
                group.classification or "—",
            ] + _record_tail(group.opened_at, group.report if group.report_id else None))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش تعبئة شكاير مسجلة في الوردية دي.")

    if section == "delivery":
        columns = ["#", _t("جهة التسليم"), _t("اللي اتسلّم"), _t("رقم البجزة"),
                   _t("السايلو"), _t("رقم C"), _t("العميل"), _t("الكنسة (طن)")]
        rows = []
        deliveries = Delivery.objects.filter(flt["matches"]).select_related("report").prefetch_related(
            "lines__bag__cycle", "lines__sack_group__source_bag__cycle").order_by("-delivered_at", "-pk")
        index = 0
        for delivery in deliveries:
            report = delivery.report if delivery.report_id else None
            lines = list(delivery.lines.all())
            if not lines:
                index += 1
                rows.append([
                    index, delivery.destination_label, "—", "—", "—", "—",
                    delivery.customer.name if delivery.customer_id else "—",
                    trim_decimal(Decimal(delivery.broom_kg or 0) / Decimal("1000")),
                ] + _record_tail(delivery.delivered_at, report))
                continue
            for line in lines:
                index += 1
                if line.bag_id:
                    bag = line.bag
                    kind = _t("بجزة")
                elif line.sack_group_id:
                    bag = line.sack_group.source_bag
                    kind = _t("شكاير")
                else:
                    bag = None
                    kind = "—"
                rows.append([
                    index,
                    delivery.destination_label,
                    kind,
                    bag.number if bag else "—",
                    bag.silo if bag else "—",
                    bag.cycle.number if bag and bag.cycle_id else "—",
                    delivery.customer.name if delivery.customer_id else "—",
                    trim_decimal(Decimal(delivery.broom_kg or 0) / Decimal("1000")),
                ] + _record_tail(delivery.delivered_at, report))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش تسليم مسجل في الوردية دي.")

    if section == "return-store":
        columns = ["#", _t("النوع"), _t("رقم الطن"), _t("رقم C"), _t("الباتش"), _t("عدد الشكاير"), _t("الكمية (طن)")]
        rows = []
        returns = WarehouseReturn.objects.filter(flt["matches"]).select_related("report").order_by("-returned_at", "-pk")
        for index, item in enumerate(returns, 1):
            rows.append([
                index,
                item.get_kind_display(),
                item.ton_number,
                item.c_number or "—",
                item.batch or "—",
                item.sacks_count or "—",
                item.tons if item.kind == "sack" else "—",
            ] + _record_tail(item.returned_at, item.report if item.report_id else None))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش مرتجع من المخزن في الوردية دي.")

    if section == "return-customers":
        columns = ["#", _t("العميل"), _t("تاريخ المرتجع"), _t("الكمية (طن)"), _t("اتصرف"), _t("الباقي"), _t("ملاحظة")]
        rows = []
        returns = CustomerReturn.objects.filter(flt["matches"]).select_related("report").order_by("-created_at", "-pk")
        for index, item in enumerate(returns, 1):
            rows.append([
                index,
                item.customer_name,
                item.returned_on.strftime("%d/%m/%Y") if item.returned_on else "—",
                trim_decimal(item.tons),
                trim_decimal(item.disposed_tons),
                trim_decimal(item.remaining_tons),
                item.note or "—",
            ] + _record_tail(item.created_at, item.report if item.report_id else None))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش مرتجع من العملاء في الوردية دي.")

    if section == "preparation":
        columns = ["#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"),
                   _t("القسم"), _t("الإخطار"), _t("PI"), _t("باتش التعبئة"), _t("عدد الشكاير")]
        rows = []
        preps = Preparation.objects.filter(flt["matches"]).select_related(
            "bag", "bag__cycle", "notification", "instalment", "report").order_by("-prepared_at", "-pk")
        for index, prep in enumerate(preps, 1):
            rows.append([
                index,
                prep.bag.number if prep.bag_id else "—",
                prep.bag.silo if prep.bag_id else "—",
                prep.bag.cycle.number if prep.bag_id and prep.bag.cycle_id else "—",
                _t(dict(PREPARATION_SECTIONS).get(prep.section, "")) or (prep.section or "—"),
                prep.notification.number if prep.notification_id else "—",
                prep.instalment.pi if prep.instalment_id else "—",
                prep.packing_batch or "—",
                prep.sacks_count or "—",
            ] + _record_tail(prep.prepared_at, prep.report if prep.report_id else None))
        return columns + [_t(c) for c in RECORD_TAIL_COLUMNS], rows, _t("مفيش تجهيز مسجل في الوردية دي.")

    return [], [], _t("القسم ده لسه بيتحدد.")



@login_required(login_url="dcp:login")
def records_hub(request):
    """البيانات المسجلة: نفس سبعة أقسام الإدخال، وكل قسم بيعرض اللي اتسجل فيه."""
    return render(request, "dcp/records_hub.html", {
        "sections": [(key, _t(label)) for key, label in RECORD_SECTION_LIST],
        "day": _day_shift(),
        "flt": _records_filter(request),
        "filter_action": reverse("dcp:records"),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
    })



def _records_report_q(flt):
    """فلتر الورديات من فلتر الأقسام: نفس الشروط من غير بادئة «report__»."""
    report_q = Q()
    for child in flt["matches"].children:
        if isinstance(child, tuple):
            report_q &= Q(**{child[0].replace("report__", "", 1): child[1]})
    return report_q



def _records_export(request, section, kind):
    """تصدير قسم من البيانات المسجلة — إكسل أو PDF — بنفس الفلتر اللي على الشاشة."""
    name = dict(RECORD_SECTION_LIST).get(section)
    if name is None:
        raise Http404("لا يوجد شيء هنا.")
    name = _t(name)
    flt = _records_filter(request)
    stamp = timezone.localdate().strftime("%Y%m%d")
    base = f"dcp-{section}-{stamp}"

    if section == "production":
        reports = list(
            DcpReport.objects.filter(_records_report_q(flt)).order_by("-date", "-shift_group", "-shift_no", "-pk")
        )
        if kind == "pdf":
            content = pdf.bags_pdf(reports, title=name)
            content_type = "application/pdf"
            filename = base + ".pdf"
        else:
            content = exports.bags_workbook(reports, title=name)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = base + ".xlsx"
    else:
        columns, rows, _empty = _records_rows(section, flt)
        subtitle = flt["label"].replace(" · ", " — ")
        if kind == "pdf":
            content = pdf.table_pdf(name, columns, rows, subtitle=subtitle)
            content_type = "application/pdf"
            filename = base + ".pdf"
        else:
            content = exports.records_workbook(name, columns, rows, subtitle=subtitle)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = base + ".xlsx"

    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response



@login_required(login_url="dcp:login")
def records_section_xlsx(request, section):
    return _records_export(request, section, "xlsx")



@login_required(login_url="dcp:login")
def records_section_pdf(request, section):
    return _records_export(request, section, "pdf")



@login_required(login_url="dcp:login")
def records_section(request, section):
    """قسم من البيانات المسجلة: اللي اتسجل في اليوم والوردية، للقراءة بس."""
    name = dict(RECORD_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:records")
    flt = _records_filter(request)
    if section == "loading":
        return render(request, "dcp/records_loading_hub.html", {
            "sections": [(key, _t(label)) for key, label in LOADING_SECTION_LIST],
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": "loading"}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
        })
    if section == "production":
        # إنتاج البجزات: نفس جدول شاشة الإدخال بالظبط (نفس الصفوف والأعمدة
        # والشكل)، بس للعرض من غير تعديل.
        blocks = []
        # فلتر الأقسام مبني على «report__…» (البجزات والشكاير)، وهنا الفلتر
        # على الورديات نفسها، فبنشيل البادئة.
        report_q = Q()
        for child in flt["matches"].children:
            if isinstance(child, tuple):
                report_q &= Q(**{child[0].replace("report__", "", 1): child[1]})
        reports = DcpReport.objects.filter(report_q).order_by("-date", "-shift_group", "-shift_no", "-pk")
        for report in reports:
            _bags, grid_rows, orphans = _classify_rows(report, False, False)
            if not grid_rows and not orphans:
                continue
            blocks.append({"report": report, "rows": grid_rows, "orphans": orphans})
        from dcp import items as item_tools

        return render(request, "dcp/records_production.html", {
            "chem_items": item_tools.chem_items(),
            "phys_items": item_tools.phys_items(),
            "section_name": _t(name),
            "section": section,
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
            "blocks": blocks,
            "empty_note": _t("مفيش بجزات مسجلة في الوردية دي."),
            "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
            "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
        })

    columns, rows, empty = _records_rows(section, flt)
    return render(request, "dcp/records_section.html", {
        "section_name": _t(name),
        "section": section,
        "day": _day_shift(),
        "flt": flt,
        "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
        "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
    })



def _export_loading_table(section, flt):
    """جدول قسم تصدير في البيانات المسجلة: الإخطار والـ PI، والعربيات والحاويات.

    كل قائمة تحميل بتظهر في سطر: أرقام الحاويات، وعربياتها بأوزانها، وإجمالي
    الأوزان اللي على الحاويات.
    """
    columns = ["#"]
    if flt["mode"] != "shift":
        columns.append(_t("التاريخ"))
    columns += [
        _t("الوقت"), _t("الإخطار"), "PI",
        _t("أرقام الحاويات"), _t("عدد العربيات"), _t("أرقام العربيات"),
        _t("أوزان العربيات (Gross / Net)"),
        _t("Net WT (طن)"), _t("Gross WT (طن)"),
        "QC Specialist", "QC Chemist",
    ]
    rows = []
    slips = (
        ExportBagsLoading.objects.filter(flt["matches"], section=section)
        .select_related("notification", "instalment")
        .prefetch_related("containers", "trucks__containers")
        .order_by("-created_at", "-pk")
    )
    for index, slip in enumerate(slips, 1):
        containers = list(slip.containers.all())
        trucks = list(slip.trucks.all())
        container_numbers = []
        for row in containers:
            for number in (row.container_no, row.container_no_2):
                if number:
                    container_numbers.append(number)
        truck_numbers = [truck.car_number or "—" for truck in trucks]
        truck_weights = [
            f"{truck.car_number or '—'}: {trim_decimal(truck.gross_wt)} / {trim_decimal(truck.net_wt)}"
            for truck in trucks
        ]
        net_total = sum((row.net_wt for row in containers), Decimal("0"))
        gross_total = sum((row.gross_wt for row in containers), Decimal("0"))
        row = [index]
        if flt["mode"] != "shift":
            row.append(slip.date.strftime("%d/%m/%Y") if slip.date else "—")
        row += [
            _clock(slip.created_at),
            slip.notification.number,
            slip.instalment.pi or "—",
            "، ".join(container_numbers) or "—",
            len(trucks) or "—",
            "، ".join(truck_numbers) or "—",
            " · ".join(truck_weights) or "—",
            trim_decimal(net_total),
            trim_decimal(gross_total),
            slip.qc_specialist_name or "—",
            slip.qc_chemist_name or "—",
        ]
        rows.append(row)
    label = _t(dict(LOADING_SECTION_LIST).get(section, ""))
    empty = _t("مفيش تحميل {a1} مسجل في الوردية دي.").format(a1=label) if label else _t("مفيش تحميل مسجل في الوردية دي.")
    return columns, rows, empty


def _local_loading_table(section, flt):
    """جدول قسم محلي: كل عربية في سطر — رقمها وأرقامها ووزنها.

    العربية هي رأس قائمة التحميل، فالسطر هنا = قائمة تحميل = عربية واحدة.
    """
    columns = ["#"]
    if flt["mode"] != "shift":
        columns.append(_t("التاريخ"))
    columns += [
        _t("الوقت"), _t("العميل"), _t("العربية"), _t("الأرقام"),
        _t("نوع التحميل"), _t("Net WT (طن)"), _t("Gross WT (طن)"),
        _t("اللي سجّلها"), _t("كيميائي الوردية"),
    ]
    rows = []
    loadings = (
        LocalLoading.objects.filter(flt["matches"], section=section)
        .select_related("customer", "created_by", "qc_chemist")
        .prefetch_related("rows")
        .order_by("-created_at", "-pk")
    )
    for index, loading in enumerate(loadings, 1):
        lines = list(loading.rows.all())
        kinds = []
        for line in lines:
            kind = line.loading_type or ""
            if kind and kind not in kinds:
                kinds.append(kind)
        row_numbers = [line.numbers for line in lines if (line.numbers or "").strip()]
        numbers = (loading.numbers or "").strip() or "، ".join(row_numbers)
        row = [index]
        if flt["mode"] != "shift":
            row.append(loading.date.strftime("%d/%m/%Y") if loading.date else "—")
        row += [
            _clock(loading.created_at),
            loading.customer_name or (loading.customer.name if loading.customer_id else "—"),
            loading.car_number or "—",
            numbers or "—",
            " / ".join(kinds) or "—",
            trim_decimal(loading.net_total),
            trim_decimal(loading.gross_total),
            _person_name(loading.created_by) if loading.created_by_id else "—",
            loading.qc_chemist_name or "—",
        ]
        rows.append(row)
    label = _t(dict(LOADING_SECTION_LIST).get(section, ""))
    empty = _t("مفيش تحميل {a1} مسجل في الوردية دي.").format(a1=label) if label else _t("مفيش تحميل مسجل في الوردية دي.")
    return columns, rows, empty


def _bulk_loading_table(flt):
    """جدول تحميل البالك: الإخطار والـ PI والوزن القائم."""
    columns = ["#"]
    if flt["mode"] != "shift":
        columns.append(_t("التاريخ"))
    columns += [_t("الوقت"), _t("الإخطار"), "PI", _t("Gross WT (طن)"), _t("ملاحظات")]
    rows = []
    loadings = (
        LocalLoading.objects.filter(flt["matches"], section="bulk_export")
        .select_related("notification", "instalment")
        .prefetch_related("rows")
        .order_by("-created_at", "-pk")
    )
    for index, loading in enumerate(loadings, 1):
        gross = sum((line.gross_wt for line in loading.rows.all()), Decimal("0"))
        row = [index]
        if flt["mode"] != "shift":
            row.append(loading.date.strftime("%d/%m/%Y") if loading.date else "—")
        row += [
            _clock(loading.created_at),
            loading.notification.number if loading.notification_id else "—",
            loading.instalment.pi if loading.instalment_id else "—",
            trim_decimal(gross),
            loading.note or "—",
        ]
        rows.append(row)
    return columns, rows, _t("مفيش تحميل بالك مسجل في الوردية دي.")


def loading_section_table(section, flt):
    """(الأعمدة، السطور، رسالة الفراغ) لقسم من أقسام قائمة التحميل في البيانات المسجلة."""
    if section in ("bags-export", "sacks-export"):
        return _export_loading_table(section.replace("-", "_"), flt)
    if section in ("bags-local", "sacks-local"):
        return _local_loading_table(section.replace("-", "_"), flt)
    if section == "bulk-export":
        return _bulk_loading_table(flt)
    return [], [], _t("القسم ده لسه بيتحدد — بياناته هتيجي مع قسم الإدخال بتاعه.")


@login_required(login_url="dcp:login")
def records_loading_section(request, section):
    """قسم من أقسام قائمة التحميل في البيانات المسجلة."""
    name = _t(dict(LOADING_SECTION_LIST).get(section) or "")
    if not name:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:records_section", section="loading")
    day = _day_shift()
    flt = _records_filter(request)
    columns, rows, empty = loading_section_table(section, flt)
    return render(request, "dcp/records_section.html", {
        "section_name": name,
        "section": section,
        "day": day,
        "flt": flt,
        "filter_action": reverse("dcp:records_loading_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "loading_section": section,
        "export_xlsx": reverse("dcp:records_loading_xlsx", kwargs={"section": section}),
        "export_pdf": reverse("dcp:records_loading_pdf", kwargs={"section": section}),
    })


def _records_loading_export(request, section, kind):
    """تصدير قسم تحميل — إكسل أو PDF — بنفس الأعمدة اللي على الشاشة."""
    name = _t(dict(LOADING_SECTION_LIST).get(section) or "")
    if not name:
        raise Http404("لا يوجد شيء هنا.")
    flt = _records_filter(request)
    columns, rows, _empty = loading_section_table(section, flt)
    subtitle = flt["label"].replace(" · ", " — ")
    stamp = timezone.localdate().strftime("%Y%m%d")
    base = f"dcp-loading-{section}-{stamp}"
    if kind == "pdf":
        content = pdf.table_pdf(name, columns, rows, subtitle=subtitle)
        content_type = "application/pdf"
        filename = base + ".pdf"
    else:
        content = exports.records_workbook(name, columns, rows, subtitle=subtitle)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = base + ".xlsx"
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="dcp:login")
def records_loading_xlsx(request, section):
    return _records_loading_export(request, section, "xlsx")


@login_required(login_url="dcp:login")
def records_loading_pdf(request, section):
    return _records_loading_export(request, section, "pdf")


@login_required(login_url="dcp:login")
def records_section(request, section):
    """قسم من البيانات المسجلة: اللي اتسجل في اليوم والوردية، للقراءة بس."""
    name = dict(RECORD_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:records")
    flt = _records_filter(request)
    if section == "loading":
        return render(request, "dcp/records_loading_hub.html", {
            "sections": [(key, _t(label)) for key, label in LOADING_SECTION_LIST],
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": "loading"}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
        })
    if section == "production":
        # إنتاج البجزات: نفس جدول شاشة الإدخال بالظبط (نفس الصفوف والأعمدة
        # والشكل)، بس للعرض من غير تعديل.
        blocks = []
        # فلتر الأقسام مبني على «report__…» (البجزات والشكاير)، وهنا الفلتر
        # على الورديات نفسها، فبنشيل البادئة.
        report_q = Q()
        for child in flt["matches"].children:
            if isinstance(child, tuple):
                report_q &= Q(**{child[0].replace("report__", "", 1): child[1]})
        reports = DcpReport.objects.filter(report_q).order_by("-date", "-shift_group", "-shift_no", "-pk")
        for report in reports:
            _bags, grid_rows, orphans = _classify_rows(report, False, False)
            if not grid_rows and not orphans:
                continue
            blocks.append({"report": report, "rows": grid_rows, "orphans": orphans})
        from dcp import items as item_tools

        return render(request, "dcp/records_production.html", {
            "chem_items": item_tools.chem_items(),
            "phys_items": item_tools.phys_items(),
            "section_name": _t(name),
            "section": section,
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
            "blocks": blocks,
            "empty_note": _t("مفيش بجزات مسجلة في الوردية دي."),
            "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
            "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
        })

    columns, rows, empty = _records_rows(section, flt)
    return render(request, "dcp/records_section.html", {
        "section_name": _t(name),
        "section": section,
        "day": _day_shift(),
        "flt": flt,
        "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
        "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
    })



@login_required(login_url="dcp:login")
def records_loading_section(request, section):
    """قسم من أقسام قائمة التحميل في البيانات المسجلة."""
    name = _t(dict(LOADING_SECTION_LIST).get(section) or "")
    if name is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:records_section", section="loading")
    day = _day_shift()
    flt = _records_filter(request)
    columns, rows = [], []
    empty = _t("القسم ده لسه بيتحدد — بياناته هتيجي مع قسم الإدخال بتاعه.")
    if section == "bags-export":
        columns = ["#", _t("الوقت"), _t("الإخطار"), "PI", _t("الحاويات"), "QC Specialist", "QC Chemist"]
        if flt["mode"] != "shift":
            columns.insert(1, _t("التاريخ"))
        slips = ExportBagsLoading.objects.filter(flt["matches"], section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")
        for index, slip in enumerate(slips.order_by("-created_at", "-pk"), 1):
            row = [
                index,
                _clock(slip.created_at),
                slip.notification.number,
                slip.instalment.pi or "—",
                slip.containers_total,
                slip.qc_specialist_name or "—",
                slip.qc_chemist_name or "—",
            ]
            if flt["mode"] != "shift":
                row.insert(1, slip.date.strftime("%d/%m/%Y") if slip.date else "—")
            rows.append(row)
        empty = _t("مفيش تحميل بجزات تصدير مسجل في الوردية دي.")
    return render(request, "dcp/records_section.html", {
        "section_name": _t(name),
        "section": section,
        "day": day,
        "flt": flt,
        "filter_action": reverse("dcp:records_loading_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "loading_section": section,
    })

