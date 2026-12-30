"""البيانات المسجلة — قايمة مسطحة بنفس شكل شيت المستخدم.

صف لكل بجزة، وقبل كل مجموعة بجزات صف العينة الممثلة اللي شايل رقم البالتة
وأرقام البجزات (زي 12C 1+2+3+4+5). الشاشة للعرض بس — مفيش أي تعديل من هنا.
"""

from collections import OrderedDict
from datetime import date
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _t
from dcp.models import CLASS_LABELS, Bag, DcpReport, NoteEdit, PROPERTY_LABELS
from dcp.production import normalize_number_text


HEADERS = [
    "PRO DATE",
    "Product",
    "PRO",
    "Shift",
    "PACKING",
    "PALLET NUMBER",
    "M.C%",
    "P2O5%",
    "F ppm",
    "Cl %",
    "B.D",
    "Ca %",
    "التصنيف",
    "R-C",
    "W-C",
    "ملاحظة كيميائية",
    "ملاحظات أخرى",
    "تعديلات الملاحظة والتحاليل",
]

PRODUCT = "DCP"
PACKING = "BAGS"


def _date_text(value):
    return value.strftime("%d/%m/%Y") if value else ""


def _num(value, digits=None):
    """رقم من غير أصفار زيادة: 3.8 مش 3.8000، و1650 مش 1650.0000."""
    if value is None:
        return ""
    try:
        number = Decimal(str(value)).normalize()
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    if digits is not None:
        number = number.quantize(Decimal(1).scaleb(-int(digits)))
    if number == number.to_integral_value():
        return str(number.quantize(Decimal(1)))
    return format(number, "f")


def _shift_label(report):
    return str(report.shift_label or "")


def filters_from(request):
    q = request.GET
    return {
        "date_from": q.get("date_from") or "",
        "date_to": q.get("date_to") or "",
        "cycle": q.get("cycle") or "",
        "shift_no": q.get("shift_no") or "",
        "silo": q.get("silo") or "",
        "number": (q.get("number") or "").strip(),
    }


def _whole_number(value):
    """الرقم الصحيح اللي في خانة الفلتر، أو None لو الخانة فيها كلام مش رقم.

    الفلتر بالكلام على خانة رقمية كان بيرمي ValueError جوه الاستعلام ويرجّع
    500 (زي /search/?number=abc). دلوقتي بيرجّع None، والفلتر اللي مالوش رقم
    صحيح بيرجّع نتيجة فاضية بدل ما الصفحة تقع.
    """
    text = normalize_number_text(value)
    if not text:
        return None
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _filter_date(value):
    """التاريخ من خانة الفلتر (yyyy-mm-dd)، أو None لو الخانة مش تاريخ."""
    text = normalize_number_text(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def build(filters):
    """يرجّع صفوف الشيت بالترتيب: صف العينة، وبعده بجزاتها."""
    qs = Bag.objects.select_related(
        "report", "group", "cycle", "rc_reason", "wc_reason", "physical_cause"
    )
    if filters.get("date_from"):
        start = _filter_date(filters["date_from"])
        qs = qs.none() if start is None else qs.filter(report__date__gte=start)
    if filters.get("date_to"):
        end = _filter_date(filters["date_to"])
        qs = qs.none() if end is None else qs.filter(report__date__lte=end)
    if filters.get("cycle"):
        cycle_number = _whole_number(filters["cycle"])
        qs = qs.none() if cycle_number is None else qs.filter(cycle__number=cycle_number)
    if filters.get("shift_no"):
        shift_no = _whole_number(filters["shift_no"])
        qs = qs.none() if shift_no is None else qs.filter(report__shift_no=shift_no)
    if filters.get("silo"):
        qs = qs.filter(silo=filters["silo"])
    # رقم البجزة لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
    if filters.get("number") and not filters.get("cycle"):
        qs = qs.none()
    elif filters.get("number"):
        number = _whole_number(filters["number"])
        qs = qs.none() if number is None else qs.filter(number=number)

    qs = qs.order_by("report__date", "report__shift_no", "cycle__number", "number")

    # آخر تعديل على الملاحظة الكيميائية لكل عينة — بيتعرض في عمود لوحده.
    grouped = OrderedDict()
    orphans = []
    for bag in qs:
        key = (bag.report_id, bag.group_id)
        if bag.group_id is None:
            orphans.append(bag)
            continue
        grouped.setdefault(key, []).append(bag)

    from dcp.models import ChemistryEdit

    group_ids = [gid for (_rid, gid) in grouped.keys() if gid]
    latest_edit = {}
    for edit in NoteEdit.objects.filter(
        group_id__in=group_ids
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_edit.setdefault(edit.group_id, edit)
    chem_lines = {}
    for edit in ChemistryEdit.objects.filter(
        group_id__in=group_ids
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_lines.setdefault(edit.group_id, []).append(edit.line)

    rows = []
    for (report_id, _group_id), bags in grouped.items():
        first = bags[0]
        report = first.report
        group = first.group
        numbers = [str(b.number) for b in bags]

        # صف العينة الممثلة: رقم البالتة وأرقام البجزات
        rows.append({
            "kind": "sample",
            "cells": [
                _date_text(report.date),
                PRODUCT,
                report.shift_group,
                _shift_label(report),
                PACKING,
                f"{group.code} {'+'.join(numbers)}".strip(),
                _num(group.mc),
                _num(group.p2o5),
                _num(group.f_ppm),
                _num(group.cl),
                _num(group.bd),
                _num(group.ca),
                CLASS_LABELS.get(group.classification, ""),
                group.rc_codes or (group.rc_reason.code if group.rc_reason_id else ""),
                group.wc_codes or (group.wc_reason.code if group.wc_reason_id else ""),
                group.note or "",
                group.open_note or "",
                " | ".join(
                    ([latest_edit[group.pk].line] if group.pk in latest_edit else [])
                    + chem_lines.get(group.pk, [])
                ),
            ],
            "silo": first.silo,
            "report": report,
            "group": group,
            "bags": bags,
        })

        for bag in bags:
            rows.append({
                "kind": "bag",
                "cells": [
                    _date_text(report.date),
                    PRODUCT,
                    report.shift_group,
                    _shift_label(report),
                    PACKING,
                    str(bag.number),
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    CLASS_LABELS.get(bag.classification, ""),
                    bag.rc_codes or (bag.rc_reason.code if bag.rc_reason_id else ""),
                    bag.wc_codes or (bag.wc_reason.code if bag.wc_reason_id else ""),
                    "",
                    "",
                    "",
                ],
                "silo": bag.silo,
                "report": report,
                "group": group,
                "bag": bag,
            })

    for bag in orphans:
        report = bag.report
        rows.append({
            "kind": "bag",
            "cells": [
                _date_text(report.date),
                PRODUCT,
                report.shift_group,
                _shift_label(report),
                PACKING,
                str(bag.number),
                "",
                "",
                "",
                "",
                "",
                "",
                CLASS_LABELS.get(bag.classification, ""),
                bag.physical_cause.code if bag.physical_cause_id else "",
                bag.rc_codes or (bag.rc_reason.code if bag.rc_reason_id else ""),
                bag.wc_codes or (bag.wc_reason.code if bag.wc_reason_id else ""),
                _t("من غير عينة"),
                "",
                "",
            ],
            "silo": bag.silo,
            "report": report,
            "group": None,
            "bag": bag,
        })

    bags_count = sum(1 for r in rows if r["kind"] == "bag")
    samples_count = sum(1 for r in rows if r["kind"] == "sample")

    # عناصر التحليل المضافة: عمود لكل عنصر شغال في آخر الشيت
    from dcp import items as item_tools

    bags_in_rows = [row["bag"] for row in rows if row.get("bag") is not None]
    sample_map, bag_map = item_tools.sheet_maps(bags_in_rows)
    extra_headers = item_tools.column_headers()
    for row in rows:
        bag = row.get("bag")
        row["cells"] = list(row["cells"]) + (
            item_tools.sheet_cells(bag, sample_map, bag_map) if bag is not None
            else [""] * len(extra_headers))

    return {
        "headers": [_t(header) for header in HEADERS] + extra_headers,
        "rows": rows,
        "bags_count": bags_count,
        "samples_count": samples_count,
        "reports_count": len({r["report"].id for r in rows}),
    }


PLANT_HEADER = "المصنع"


def _gcc_plant_rows(user):
    """مصانع GCC اللي المستخدم يقدر يدخلها — من سجل المصانع، وبعدها سطر الجدول نفسه."""
    from gcc import models as gcc_models
    from portal import plants as registry

    codes = [entry.code for entry in registry.entries(user) if entry.kind == "gcc"]
    if not codes:
        return []
    return list(
        gcc_models.Plant.objects.filter(code__in=codes, is_active=True).order_by("code")
    )


def _gcc_rows(filters, plant):
    """بجزات مصنع GCC في نفس شكل صفوف الشيت، وعمود المصنع بيقول مصدرها."""
    from gcc import models as gcc_models

    token = gcc_models.set_current_plant(plant)
    try:
        qs = gcc_models.Bag.objects.select_related("report", "group")
        if filters.get("date_from"):
            start = _filter_date(filters["date_from"])
            qs = qs.none() if start is None else qs.filter(report__date__gte=start)
        if filters.get("date_to"):
            end = _filter_date(filters["date_to"])
            qs = qs.none() if end is None else qs.filter(report__date__lte=end)
        if filters.get("shift_no"):
            shift_no = _whole_number(filters["shift_no"])
            qs = qs.none() if shift_no is None else qs.filter(report__shift_no=shift_no)
        if filters.get("silo"):
            qs = qs.filter(silo=filters["silo"])
        if filters.get("number"):
            number = _whole_number(filters["number"])
            qs = qs.none() if number is None else qs.filter(number=number)
        qs = qs.order_by("report__date", "report__shift_no", "number")

        rows = []
        for bag in qs:
            report = bag.report
            group = bag.group
            rows.append({
                "kind": "bag",
                "plant": plant.code,
                "cells": [
                    plant.code,
                    _date_text(report.date),
                    plant.code,
                    report.shift_group,
                    _shift_label(report),
                    PACKING,
                    str(bag.number),
                    _num(group.mc) if group else "",
                    _num(group.p2o5) if group else "",
                    _num(group.f_ppm) if group else "",
                    _num(group.cl) if group else "",
                    _num(group.bd) if group else "",
                    _num(group.ca) if group else "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ],
                "silo": bag.silo,
                "report": report,
                "group": group,
                "bag": bag,
            })
    finally:
        gcc_models.reset_current_plant(token)
    return rows


def build_all_plants(filters, user):
    """نفس الشيت، بس على كل المصانع اللي المستخدم يقدر يدخلها في نتيجة واحدة.

    عمود «المصنع» أول عمود، فبجزة GCC عمرها ما تتعرض كأنها بجزة DCP.
    """
    data = build(filters)
    rows = [dict(row, cells=["DCP"] + row["cells"]) for row in data["rows"]]
    bags_count = data["bags_count"]
    report_keys = {(row.get("plant", "DCP"), row["report"].pk) for row in data["rows"]}
    for plant in _gcc_plant_rows(user):
        extra = _gcc_rows(filters, plant)
        rows.extend(extra)
        bags_count += len(extra)
        report_keys |= {(plant.code, row["report"].pk) for row in extra}
    return {
        "headers": [_t(PLANT_HEADER)] + data["headers"],
        "rows": rows,
        "bags_count": bags_count,
        "samples_count": data["samples_count"],
        "reports_count": len(report_keys),
    }


def filter_choices():
    from dcp.models import Cycle, SILO_CHOICES, SHIFT_CHOICES
    return {
        "cycles": Cycle.objects.order_by("number"),
        "silos": SILO_CHOICES,
        "shifts": SHIFT_CHOICES,
    }
