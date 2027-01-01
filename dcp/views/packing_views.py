"""packing_views: moved verbatim out of dcp/views.py."""

import os
import re
from collections import OrderedDict
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import models, transaction
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t
from dcp import pdf, rotation
from dcp import exports
from dcp.services import packing_side
from dcp.services import preparation as prep_service
from dcp.models import Country, Customer, DeliveryLine, LoadingLine, PackingBatch, PackingBoxNumbers, PackingSpec, Preparation, SackGroup, CLASS_LABELS, Bag, DcpReport, SalesInstalment, SalesNotification, trim_decimal
from .common_views import json_for_script, _shift_guard, sacks_per_bag, sacks_tons_value, sacks_tons, _ton_rows, _colour_reason, _delivery_when, stash_post, pop_post
from .production_views import ALL_BAGS_PER_PAGE
from .spec_views import spec
from .delivery_views import _bag_for_edit, _lock_delivery_tons


PACKING_START_ROWS = 3

_ROW_PROBLEM = re.compile(r"^الصف (\d+):\s*(.*)$")


def _row_errors(problems):
    """أخطاء كل صف لوحده، من رسايل «الصف N: ...»."""
    found = {}
    for text in problems:
        match = _ROW_PROBLEM.match((text or "").strip())
        if match:
            found.setdefault(int(match.group(1)) - 1, []).append(match.group(2))
    return found


def _posted_sack_rows(request, indexes, problems):
    """الصفوف اللي كتبها العامل بقيمها، عشان ترجع في الشاشة لو الحفظ اترفض."""
    default_code = (request.POST.get("default_code") or "").strip()
    errors = _row_errors(problems)
    rows = []
    for index in indexes:
        rows.append({
            "index": index,
            "bag": (request.POST.get(f"row{index}_bag") or "").strip(),
            "code": (request.POST.get(f"row{index}_code") or "").strip() or default_code,
            "batch": (request.POST.get(f"row{index}_batch") or "").strip(),
            "error": " · ".join(errors.get(index, [])),
        })
    return rows



@login_required(login_url="dcp:login")
def sacks_entry(request):
    """تعبئة الشكاير: رقم رقم تحت بعضه في جدول زي الإكسل.

    كل صف طن (بجزة) بيتعبّى: بيكتب رقم السي ورقم البجزة، والصف بيوري تاريخ
    الإنتاج والتصنيف وسبب اللون وحالة الطن. الطن اللي اتسلّم للمخزن مش بيتعبّى.
    """
    current = rotation.shift_at(timezone.now())
    chosen = request.GET.get("report") or request.POST.get("report") or ""
    report = None
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    window = rotation.window_text(request.user, report)

    saved = list(
        SackGroup.objects.filter(report=report)
        .select_related(
            "source_bag__group", "source_bag__report",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
            "source_bag__group__rc_reason", "source_bag__group__wc_reason",
        )
        .order_by("opened_at", "pk")
    )
    # الشكاير المتسلّمة بتتكتب في عمود الحالة على الصف المحفوظ، مش «متعبّى» بس.
    sack_deliveries = {}
    for line in (
        DeliveryLine.objects.filter(sack_group__in=saved)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
    ):
        delivery = line.delivery
        sack_deliveries[line.sack_group_id] = _delivery_when(delivery) + " · شكاير"
    bags = list(
        Bag.objects.select_related(
            "group", "report", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    def _page(rows=None):
        """الصفحة كاملة. لو الحفظ اترفض، الصفوف اللي كتبها بترجع بقيمها زي ما هي."""
        new_rows = rows if rows is not None else [
            {"index": i, "bag": "", "code": "", "batch": "", "error": ""}
            for i in range(len(saved), len(saved) + PACKING_START_ROWS)
        ]
        return render(request, "dcp/sacks.html", {
        "report": report,
        "shift": current,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "saved": saved,
        "batches": _batch_codes(),
        "batches_local": _batch_codes("local"),
        "batches_export": _batch_codes("export"),
        "sack_deliveries": sack_deliveries,
        "new_rows": new_rows,
        "blank_rows": [row["index"] for row in new_rows],
        "empty": not Bag.objects.exists(),
        "ton_json": json_for_script(_ton_rows(bags)),
        })

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        indexes = sorted({
            int(key.split("_")[0][3:])
            for key in request.POST
            if key.startswith("row") and key.split("_")[0][3:].isdigit()
        })
        default_code = (request.POST.get("default_code") or "").strip()
        batch_names = _batch_codes_with_export()
        export_instalments = {
            str(line.pk): line
            for line in SalesInstalment.objects.filter(
                notification__kind="export", batch_no__gt=""
            ).select_related("notification")
        }
        instalment_by_code = _instalment_by_batch_code()
        problems, unavailable, to_create, to_update = [], [], [], []
        for index in indexes:
            number_text = (request.POST.get(f"row{index}_bag") or "").strip()
            code = (request.POST.get(f"row{index}_code") or "").strip() or default_code
            batch = (request.POST.get(f"row{index}_batch") or "").strip()
            if not number_text and not code and not batch:
                continue
            if not number_text.isdigit():
                problems.append(f"الصف {index + 1}: رقم البجزة أرقام بس")
                continue
            # الرقم لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
            same_number = Bag.objects.filter(number=int(number_text))
            if code.isdigit():
                bag = (
                    same_number.filter(cycle__number=int(code))
                    .select_related("report", "group")
                    .first()
                )
                if bag is None:
                    problems.append(
                        f"الصف {index + 1}: الطن {number_text} مش موجود تحت رقم C {code}"
                    )
                    continue
            else:
                matches = list(same_number.select_related("report", "group")[:2])
                if not matches:
                    problems.append(f"الصف {index + 1}: الطن {number_text} مش موجود في الدورة")
                    continue
                if len(matches) > 1:
                    problems.append(f"الصف {index + 1}: اكتب رقم C — الرقم {number_text} موجود في أكتر من دورة")
                    continue
                bag = matches[0]
            existing = SackGroup.objects.filter(source_bag=bag).first()
            if existing is not None and DeliveryLine.objects.filter(sack_group=existing).exists():
                unavailable.append(f"{number_text} (متسلّم — يتفتح بعد الارتجاع أو تعديل التسليم)")
                continue
            if DeliveryLine.objects.filter(bag=bag).exists():
                unavailable.append(f"{number_text} (متسلّم بجزات — يتفتح بعد الارتجاع أو تعديل التسليم)")
                continue
            # الباتش إجباري دايمًا — بالة من غير باتش ما تتحفظش، ولستة فاضية مش عذر
            if not batch:
                problems.append(f"الصف {index + 1}: الباتش ناقص")
                continue
            if batch not in batch_names:
                problems.append(f"الصف {index + 1}: الباتش {batch} مش في لستة باتشات الشكائر")
                continue
            instalment = instalment_by_code.get(batch)
            raw_instalment = (request.POST.get(f"row{index}_instalment") or "").strip()
            if raw_instalment:
                instalment = export_instalments.get(raw_instalment)
                if instalment is None:
                    problems.append(f"الصف {index + 1}: الدفعة مش موجودة.")
                    continue
                if (instalment.batch_no or "").strip() != batch:
                    problems.append(f"الصف {index + 1}: الدفعة مش بتاعة الباتش {batch}.")
                    continue
            if existing is not None:
                to_update.append((existing, batch, instalment))
            else:
                to_create.append((bag, batch, instalment))

        if unavailable or problems:
            text = "مفيش حاجة اتحفظت"
            if unavailable:
                text += " — أطنان مش متاحة: " + " · ".join(unavailable[:12])
            if problems:
                text += " — " + " · ".join(problems[:6])
            messages.error(request, text)
            return _page(_posted_sack_rows(request, indexes, problems))
        if not to_create and not to_update:
            messages.error(request, _t("مفيش صفوف فيها رقم بجزة."))
            return _page(_posted_sack_rows(request, indexes, problems))

        blocked = _shift_guard(
            request,
            [bag for bag, _batch, _inst in to_create]
            + [g.source_bag for g, _batch, _inst in to_update],
        )
        if blocked:
            messages.error(request, blocked)
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        if to_update:
            _lock_delivery_tons([group.source_bag_id for group, _batch, _inst in to_update])
            changed = 0
            with transaction.atomic():
                for group, batch, instalment in to_update:
                    if DeliveryLine.objects.filter(sack_group=group).exists():
                        continue
                    new_text = "" if instalment is not None else batch
                    if (group.batch_code != batch or group.packing_batch != new_text
                            or group.instalment_id != (instalment.pk if instalment else None)):
                        group.packing_batch = new_text
                        group.instalment = instalment
                        group.save(update_fields=["packing_batch", "instalment"])
                        changed += 1
            if changed:
                messages.success(request, _t("اتعدّل: {a1} طن متعبّى على الوردية {a2}.").format(a1=changed, a2=report.code))
            elif not to_create:
                messages.info(request, _t("مفيش تغيير في التعبئة."))

        if not to_create:
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        with transaction.atomic():
            ids = [bag.pk for bag, _batch, _inst in to_create]
            _lock_delivery_tons(ids)
            if (DeliveryLine.objects.filter(bag_id__in=ids).exists()
                    or SackGroup.objects.filter(source_bag_id__in=ids).exists()):
                messages.error(request, _t("مفيش حاجة اتحفظت. حالة طن اتغيّرت، راجع الشيت وحاول تاني."))
                return _page(_posted_sack_rows(request, indexes, problems))
            for bag, batch, instalment in to_create:
                # رقم البالته: بياخد اللي بعده جوه نفس الباتش (دفعة للتصدير، نص للمحلي).
                siblings = (
                    SackGroup.objects.filter(instalment=instalment)
                    if instalment is not None
                    else SackGroup.objects.filter(instalment__isnull=True, packing_batch=batch)
                )
                last = siblings.aggregate(top=models.Max("pallet_no"))["top"] or 0
                SackGroup.objects.create(
                    source_bag=bag,
                    sacks_count=sacks_per_bag(bag),
                    packing_batch="" if instalment is not None else batch,
                    instalment=instalment,
                    pallet_no=last + 1,
                    classification=bag.classification,
                    created_by=request.user,
                    report=report,
                )
        messages.success(request, _t("اتحفظ: {a1} طن اتعبّى على الوردية {a2}.").format(a1=len(to_create), a2=report.code))
        return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

    return _page()


def _packing_report(request):
    """وردية تعبئة الشكاير: نفس وردية المصنع، أو اللي في اللينك."""
    current = rotation.shift_at(timezone.now())
    chosen = request.GET.get("report") or ""
    report = None
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    return report, current



def _shift_tons(report):
    """أطنان الوردية: مجموع أوزان بجزاتها ÷ ١٠٠٠."""
    kg = Bag.objects.filter(report=report).aggregate(total=Sum("weight_kg"))["total"] or 0
    return trim_decimal(Decimal(kg) / Decimal("1000"))



def _packing_rows(report):
    """سطور تعبئة الشكاير للوردية: الطن وكوده وتصنيفه وسببه وحالته."""
    rows = []
    for group in (
        SackGroup.objects.filter(report=report)
        .select_related(
            "source_bag__group", "source_bag__report", "created_by",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
            "source_bag__group__rc_reason", "source_bag__group__wc_reason",
        )
        .order_by("opened_at", "pk")
    ):
        bag = group.source_bag
        rows.append({
            "group": group,
            "bag": bag,
            "code": bag.group.code if bag.group_id else "",
            "date": bag.report.date if bag.report_id else None,
            "batch": group.batch_code,
            "instalment_id": group.instalment_id or "",
            "classification": group.classification,
            "reason": _colour_reason(bag),
            "sacks": group.sacks_count,
            "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
            "tons_value": sacks_tons_value(group.sacks_count, group.weight_per_sack_kg),
        })
    return rows



@login_required(login_url="dcp:login")
def packing_spec(request):
    """مواصفة تعبئة الشكاير: كل الأدوار بتقراها، والمدير بس بيغيّر فيها."""
    can_edit = getattr(request.user, "role", "") == "manager"
    spec = PackingSpec.current()
    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        spec.batch_rule = (request.POST.get("batch_rule") or "").strip()
        spec.extra_rules = (request.POST.get("extra_rules") or "").strip()
        spec.updated_by = request.user
        spec.save()
        messages.success(request, _t("مواصفة تعبئة الشكاير اتحفظت."))
        return redirect("dcp:packing_spec")
    return render(request, "dcp/packing_spec.html", {
        "spec": spec,
        "can_edit_spec": can_edit,
    })



@login_required(login_url="dcp:login")
def packing_classify(request):
    """تصنيف أطنان تعبئة الشكاير: نفس الشيت، قراية بس، ومجمّع بالتصنيف."""
    report, current = _packing_report(request)
    if request.method == "POST":
        return _save_sacks_rows(request, back="dcp:packing_classify")
    rows = _packing_rows(report)
    can_edit, edit_note = rotation.can_edit(request.user, report)
    for row in rows:
        # الطن المتسلّم بيتقفل في بيانات الوردية كمان — بيتفتح بالارتجاع أو تعديل التسليم.
        row["status"] = _sacks_status(row["group"])
        row["delivered"] = DeliveryLine.objects.filter(sack_group=row["group"]).exists()
        row["can_edit"] = can_edit and not row["delivered"]
    counts = OrderedDict()
    for row in rows:
        key = row["classification"] or "—"
        bucket = counts.setdefault(
            key, {"label": CLASS_LABELS.get(key, key), "bags": 0, "tons": Decimal("0"), "sacks": 0}
        )
        bucket["bags"] += 1
        bucket["tons"] += row["tons_value"]
        bucket["sacks"] += row["sacks"]
    for bucket in counts.values():
        bucket["tons"] = trim_decimal(bucket["tons"])
    return render(request, "dcp/packing_classify.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "counts": counts,
        "total_tons": _shift_tons(report),
        "total_sacks": sum(row["sacks"] for row in rows),
        "total_sack_tons": trim_decimal(sum((row["tons_value"] for row in rows), Decimal("0"))),
        "can_edit": can_edit,
        "edit_note": edit_note,
        "batches": _batch_codes(),
        "batches_local": _batch_codes("local"),
        "batches_export": _batch_codes("export"),
    })



def _batch_kinds_map():
    """نوع كل كود باتش: المحلي من اللستة، والتصدير من الإخطارات."""
    kinds = {batch.code: batch.kind for batch in PackingBatch.objects.all()}
    for code in _export_batch_codes():
        kinds.setdefault(code, PackingBatch.BATCH_KIND_EXPORT)
    return kinds



@login_required(login_url="dcp:login")
def packing_shift(request):
    """بيانات وردية تعبئة الشكاير: السطور المحفوظة بوقتها ومين سجّلها، والإجماليات."""
    report, current = _packing_report(request)
    rows = _packing_rows(report)
    return render(request, "dcp/packing_shift.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "batch_kinds": json_for_script(_batch_kinds_map()),
        "total_tons": _shift_tons(report),
        "total_sacks": sum(row["sacks"] for row in rows),
        "total_sack_tons": trim_decimal(sum((row["tons_value"] for row in rows), Decimal("0"))),
    })



SACKS_DATA_EDIT_DAYS = 3



SACKS_COLUMNS = [
    "البجزة", "الباتش", "رقم C", "تاريخ الإنتاج", "التصنيف", "سبب اللون", "حالة الطن",
    "الوردية", "اليوم", "الوقت",
]



def _sacks_status(group):
    """حالة الطن في «بيانات الشكاير»: متعبّى، أو تم التسليم بوقته."""
    line = (
        DeliveryLine.objects.filter(sack_group=group)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
        .first()
    )
    if line is None or line.delivery is None:
        return _t("متعبّى")
    return _t("تم التسليم ") + _delivery_when(line.delivery)



CLASSIFY_COLUMNS = [
    "رقم الطن", "رقم C", "الباتش", "تاريخ الإنتاج", "التصنيف", "سبب اللون", "حالة الطن",
]



def _classify_rows_for_export():
    """أطنان الوردية بنفس أعمدة «بيانات الوردية» — للإكسل والـ PDF."""
    rows = []
    groups = (
        SackGroup.objects.select_related(
            "source_bag__group", "source_bag__report", "source_bag__cycle",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
        )
        .order_by("-opened_at", "-pk")
    )
    for group in groups:
        bag = group.source_bag
        report = bag.report
        rows.append([
            bag.number,
            f"{bag.c_number or (bag.cycle.number if bag.cycle_id else '')}C",
            group.packing_batch,
            report.date.strftime("%d/%m/%y") if report else "—",
            CLASS_LABELS.get(group.classification, group.classification or "—"),
            _colour_reason(bag) or "—",
            "متعبّى",
        ])
    return rows



def _sacks_rows_for_export(kind=None):
    """كل الشكاير بنفس أعمدة الشاشة — للإكسل والـ PDF.

    لو الشاشة محلي أو تصدير، التصدير بيطلع صفوفها هي بس.
    """
    rows = []
    groups = (
        _sacks_data_queryset(kind) if kind in SACKS_DATA_SIDES
        else SackGroup.objects.select_related(
            "source_bag__group", "source_bag__report", "source_bag__cycle",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
        ).order_by("-opened_at", "-pk")
    )
    for group in groups:
        bag = group.source_bag
        report = bag.report
        rows.append([
            bag.number,
            group.batch_code,
            f"{bag.c_number or (bag.cycle.number if bag.cycle_id else '')}C",
            report.date.strftime("%d/%m/%y") if report else "—",
            CLASS_LABELS.get(group.classification, group.classification or "—"),
            _colour_reason(bag) or "—",
            _sacks_status(group),
            report.shift_label if report else "—",
            report.date.strftime("%d/%m/%y") if report else "—",
            timezone.localtime(group.opened_at).strftime("%H:%M"),
        ])
    return rows



@login_required(login_url="dcp:login")
def packing_sacks_xlsx(request):
    """تصدير «بيانات الشكاير» إكسل — نفس أعمدة الشاشة."""
    kind = request.GET.get("kind")
    rows = _sacks_rows_for_export(kind)
    title = SACKS_DATA_SIDES[kind]["title"] if kind in SACKS_DATA_SIDES else "بيانات الشكاير"
    content = exports.records_workbook(
        title, SACKS_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · تصدير {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="sacks-data.xlsx"'
    return response



@login_required(login_url="dcp:login")
def packing_sacks_pdf(request):
    """تصدير «بيانات الشكاير» PDF — نفس أعمدة الشاشة."""
    kind = request.GET.get("kind")
    rows = _sacks_rows_for_export(kind)
    title = SACKS_DATA_SIDES[kind]["title"] if kind in SACKS_DATA_SIDES else "بيانات الشكاير"
    content = pdf.table_pdf(
        title, SACKS_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="sacks-data.pdf"'
    return response



@login_required(login_url="dcp:login")
def packing_shift_xlsx(request):
    """تصدير «بيانات الوردية» إكسل — نفس أعمدة الشاشة."""
    rows = _classify_rows_for_export()
    content = exports.records_workbook(
        "بيانات الوردية", CLASSIFY_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · تصدير {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="shift-data.xlsx"'
    return response



@login_required(login_url="dcp:login")
def packing_shift_pdf(request):
    """تصدير «بيانات الوردية» PDF — نفس أعمدة الشاشة."""
    rows = _classify_rows_for_export()
    content = pdf.table_pdf(
        "بيانات الوردية", CLASSIFY_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="shift-data.pdf"'
    return response



SACKS_DATA_SIDES = {
    "local": {
        "title": "بيانات شكاير محلي",
        "sub": "الشكاير المحلية — باتشاتها من لستة باتشات الشكاير المحلية بس.",
    },
    "export": {
        "title": "بيانات شكاير تصدير",
        "sub": "شكاير التصدير — باتشاتها من إخطارات التصدير ودفعاتها بس.",
    },
}


@login_required(login_url="dcp:login")
def packing_sacks_data(request):
    """الرابط القديم لبيانات الشكاير — بيفتح شاشة المحلي."""
    return redirect(reverse("dcp:packing_sacks_data_local"))


@login_required(login_url="dcp:login")
def packing_sacks_data_local(request):
    return _packing_sacks_data(request, "local")


@login_required(login_url="dcp:login")
def packing_sacks_data_export(request):
    return _packing_sacks_data(request, "export")


def _export_batch_codes_all():
    """كل أكواد باتشات التصدير — التعريف في dcp.services.packing_side."""
    return packing_side.export_batch_codes()


def _sacks_data_queryset(kind):
    """صفوف شاشة بيانات الشكاير: التصدير هو اللي عليه دفعة أو باتش تصدير، والباقي محلي."""
    is_export = packing_side.export_filter()
    groups = SackGroup.objects.select_related(
        "source_bag__group", "source_bag__report", "report", "created_by",
        "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
        "source_bag__group__rc_reason", "source_bag__group__wc_reason",
    ).order_by("-opened_at", "-pk")
    return groups.filter(is_export) if kind == "export" else groups.exclude(is_export)


def _sacks_data_batches(kind):
    """اختيارات الباتش على الشاشة: المحلي من اللستة، والتصدير من الإخطارات ودفعاتها."""
    if kind == "export":
        return [
            {"code": pair["code"], "instalment_id": pair["instalment_id"]}
            for pair in _export_batch_pairs()
        ]
    return [{"code": code, "instalment_id": ""} for code in _batch_codes("local")]


def _switch_sacks_side(request, kind):
    """المفتاح الصريح: تغيير جهة البالة محلي/تصدير.

    الجهة اللي بتتكتب هنا هي اللي بتحكم بعد كده، فتغيير الباتش ما بيقلبهاش.
    """
    back = f"dcp:packing_sacks_data_{kind}"
    raw_pk = (request.POST.get("switch") or "").strip()
    group = (
        SackGroup.objects.select_related("source_bag__report").filter(pk=raw_pk).first()
        if raw_pk.isdigit()
        else None
    )
    if group is None:
        messages.error(request, _t("البالة مش موجودة."))
        return redirect(back)
    allowed, why = _sacks_data_permission(request.user, group.source_bag.report)
    if not allowed:
        messages.error(request, why)
        return redirect(back)
    if DeliveryLine.objects.filter(sack_group=group).exists():
        messages.error(request, _t("البالة اتسلّمت — الجهة ما بتتغيرش بعد التسليم."))
        return redirect(back)
    before = packing_side.sacks_side(group)
    target = packing_side.LOCAL if before == packing_side.EXPORT else packing_side.EXPORT
    if before == target:
        messages.info(
            request,
            _t("البالة على {a1} أصلاً.").format(a1=packing_side.SIDE_LABELS[target]),
        )
        return redirect(back)
    with transaction.atomic():
        group.side = target
        group.save(update_fields=["side"])
    messages.success(
        request,
        _t("اتغيّرت جهة البالة {a1}: {a2} ← {a3}. التجهيز بقى على {a3} بس.").format(
            a1=group.pallet_no or group.pk,
            a2=packing_side.SIDE_LABELS.get(before, "—"),
            a3=packing_side.SIDE_LABELS[target],
        ),
    )
    return redirect(back)


def _sacks_side_state(bag, group):
    """حالة الطن اللي بتظهر قبل التغيير: البالة وجهتها وباتشها وحالته."""
    prep = (
        Preparation.objects.filter(bag=bag)
        .select_related("notification", "instalment")
        .first()
    )
    side = packing_side.sacks_side(group) if group is not None else ""
    return {
        "pallet": group.pallet_no if group is not None else "",
        "side": side,
        "side_label": packing_side.SIDE_LABELS.get(side, "—"),
        "batch": group.batch_code if group is not None else "",
        "sacks": group.sacks_count if group is not None else 0,
        "classification": group.classification if group is not None else "",
        "prepared": prep is not None,
        "prepared_where": prep_service.prep_where(prep) if prep is not None else "",
        "delivered": bool(group is not None and DeliveryLine.objects.filter(sack_group=group).exists()),
        "loaded": LoadingLine.objects.filter(bag=bag).exists(),
    }


@login_required(login_url="dcp:login")
def packing_sacks_side(request):
    """تغيير جهة الطن وباتشه: بتكتب رقم الطن، تشوف حالته، وتغيّر الجهة والباتش في حفظ واحد."""
    from dcp.views.delivery_views import _bag_from_ton

    ton = ((request.POST.get("ton") if request.method == "POST" else request.GET.get("ton")) or "").strip()
    code = ((request.POST.get("code") if request.method == "POST" else request.GET.get("code")) or "").strip()
    problems = []
    bag = group = None
    state = None
    if ton:
        bag, problem = _bag_from_ton(ton, code)
        if bag is None:
            problems.append(problem)
        else:
            group = (
                SackGroup.objects.select_related("instalment")
                .filter(source_bag=bag)
                .first()
            )
            if group is None:
                problems.append(f"الطن {ton}: مش متعبّى شكاير — مفيش بالة تتغيّر.")
            else:
                state = _sacks_side_state(bag, group)

    if request.method == "POST" and state is not None:
        allowed, why = _sacks_data_permission(request.user, bag.report)
        if not allowed:
            problems.append(why)
        if state["delivered"]:
            problems.append(f"الطن {ton}: البالة اتسلّمت — الجهة والباتش ما بيتغيّروش بعد التسليم.")
        if state["loaded"]:
            problems.append(f"الطن {ton}: متحمّل قبل كده — ما ينفعش يتغيّر.")
        target = (request.POST.get("side") or "").strip()
        batch = (request.POST.get("batch") or "").strip()
        instalment = None
        if target not in (packing_side.LOCAL, packing_side.EXPORT):
            problems.append("اختار الجهة الجديدة: محلي ولا تصدير.")
        elif target == packing_side.EXPORT:
            pairs = {pair["code"]: pair["instalment_id"] for pair in _export_batch_pairs()}
            if batch not in pairs:
                problems.append(f"الباتش {batch or '—'} مش من باتشات التصدير.")
            elif pairs[batch]:
                instalment = SalesInstalment.objects.filter(pk=pairs[batch]).first()
        else:
            if batch not in _batch_codes("local"):
                problems.append(f"الباتش {batch or '—'} مش من باتشات المحلي.")
        if not problems:
            before = packing_side.sacks_side(group)
            before_batch = group.batch_code
            with transaction.atomic():
                group.side = target
                group.packing_batch = batch[:40]
                group.instalment = instalment
                group.save(update_fields=["side", "packing_batch", "instalment"])
            messages.success(
                request,
                _t("اتغيّر الطن {a1}: {a2} · {a3} ← {a4} · {a5}.").format(
                    a1=ton,
                    a2=packing_side.SIDE_LABELS.get(before, "—"),
                    a3=before_batch or "—",
                    a4=packing_side.SIDE_LABELS[target],
                    a5=batch or "—",
                ),
            )
            back = reverse("dcp:packing_sacks_side") + f"?ton={ton}"
            if code:
                back += f"&code={code}"
            return redirect(back)
        group.refresh_from_db()
        state = _sacks_side_state(bag, group)

    return render(request, "dcp/packing_sacks_side.html", {
        "ton": ton,
        "code": code,
        "bag": bag,
        "group": group,
        "state": state,
        "problems": problems,
        "local_batches": [code_ for code_ in _batch_codes("local")],
        "local_codes": _batch_codes("local"),
        "export_codes": [pair["code"] for pair in _export_batch_pairs()],
        "export_batches": _export_batch_pairs(),
        "chosen_side": (request.POST.get("side") or (state or {}).get("side") or "").strip(),
        "chosen_batch": (request.POST.get("batch") or (state or {}).get("batch") or "").strip(),
    })


def _packing_sacks_data(request, kind):
    """بيانات الشكاير: كل الشكاير اللي اتعملت، صف لكل طن اتفتح شكاير.

    نفس شكل «كل البجزات»: صف العناوين والعمود الأول مثبتين، والوردية واليوم
    والوقت آخر الأعمدة. التعديل جوه الصف بيمس الطن ده لوحده، وبنفس قواعد
    شاشة تعديل تعبئة الشكاير (نافذة الوردية + الباتش من اللستة + عدد الشكاير
    في حدود وزن الطن). الشاشة اتقسمت محلي وتصدير، وكل واحدة بباتشاتها.
    """
    if request.method == "POST":
        if (request.POST.get("switch") or "").strip():
            return _switch_sacks_side(request, kind)
        return _save_sacks_rows(
            request, back=f"dcp:packing_sacks_data_{kind}", rule="sacks_data", kind=kind
        )

    groups = _sacks_data_queryset(kind)
    page = Paginator(groups, ALL_BAGS_PER_PAGE).get_page(request.GET.get("page"))
    rows = []
    for group in page.object_list:
        bag = group.source_bag
        report = bag.report
        allowed, _why = _sacks_data_permission(request.user, report)
        if allowed and DeliveryLine.objects.filter(sack_group=group).exists():
            allowed = False
        rows.append({
            "group": group,
            "bag": bag,
            "code": bag.group.code if bag.group_id else "",
            "c_number": bag.c_number or (bag.cycle.number if bag.cycle_id else ""),
            "batch": group.batch_code,
            "instalment_id": group.instalment_id or "",
            "date": report.date if report else None,
            "classification": group.classification,
            "reason": _colour_reason(bag),
            "sacks": group.sacks_count,
            "max_sacks": sacks_per_bag(bag),
            "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
            "shift_label": report.shift_label if report else "",
            "day": report.date if report else None,
            "at": group.opened_at,
            "status": _sacks_status(group),
            "side": packing_side.sacks_side(group),
            "side_label": packing_side.SIDE_LABELS.get(packing_side.sacks_side(group), "—"),
            "can_edit": allowed,
        })
    batches_side = _sacks_data_batches(kind)
    total_sacks = sum(r["sacks"] for r in rows)
    return render(request, "dcp/packing_sacks_data.html", {
        "kind": kind,
        "side": SACKS_DATA_SIDES[kind],
        "posted": pop_post(request, "sacks_data"),
        "rows": rows,
        "page": page,
        "can_edit_any": any(r["can_edit"] for r in rows),
        "total_sacks": total_sacks,
        "total_tons": trim_decimal(sum((Decimal(str(r["tons"])) for r in rows), Decimal("0"))),
        "total_rows": page.paginator.count,
        "window": rotation.window_text(request.user, page.object_list[0].report)
        if page.object_list and page.object_list[0].source_bag.report_id else "",
        "batches": _batch_codes(),
        "batches_side": batches_side,
        "batch_codes": [item["code"] for item in batches_side],
        "edit_note": _t("التعديل في بيانات الشكاير لرئيس القسم أو المدير بس، ولمدة 3 أيام من تاريخ الإنتاج.")
        if request.user.can("set.lists", "edit")
        else _t("التعديل في بيانات الشكاير لرئيس القسم أو المدير بس."),
        "edit_days": SACKS_DATA_EDIT_DAYS,
    })



def _instalment_by_batch_code():
    """كود الباتش → الدفعة، للكود اللي بيخص دفعة واحدة بس.

    الكود اللي متكرر على أكتر من دفعة مش بيحدد PI، فالبالّة بتفضل على نص الباتش
    ومبتتعلّقش بدفعة غلط.
    """
    lines = {}
    for line in (
        SalesInstalment.objects.filter(notification__kind="export", batch_no__gt="")
        .select_related("notification")
        .order_by("pk")
    ):
        code = (line.batch_no or "").strip()
        if not code:
            continue
        if code in lines:
            lines[code] = None  # متكرر — مفيش دفعة واحدة تحدد الكود
        else:
            lines[code] = line
    return {code: line for code, line in lines.items() if line is not None}


def _export_batch_pairs():
    """باتشات التصدير مع دفعاتها: الكود للعرض، ومعرّف الدفعة للحفظ لو الكود لواحد."""
    unique = _instalment_by_batch_code()
    codes = set(unique)
    for code in SalesInstalment.objects.filter(batch_no__gt="").values_list("batch_no", flat=True):
        code = (code or "").strip()
        if code:
            codes.add(code)
    return [
        {"code": code, "instalment_id": unique[code].pk if code in unique else ""}
        for code in sorted(codes)
    ]


def _batch_codes_with_export():
    """الباتشات المقبولة على البالة: لستة الشكاير + باتشات التصدير اللي جاية من الإخطارات.

    باتش التصدير مش في لستة باتشات الشكاير — مصدره الدفعة نفسها.
    """
    codes = list(_batch_codes())
    for code in SalesNotification.objects.filter(kind="export").values_list("batch_no", flat=True):
        code = (code or "").strip()
        if code and code not in codes:
            codes.append(code)
    for code in SalesInstalment.objects.filter(batch_no__gt="").values_list("batch_no", flat=True):
        code = (code or "").strip()
        if code and code not in codes:
            codes.append(code)
    return codes


def _batch_codes(kind=None):
    """أكواد الباتشات الكاملة اللي الشاشات بتختار منها.

    المحلي من لستة باتشات الشكائر، والتصدير من الإخطارات نفسها.
    """
    if kind == PackingBatch.BATCH_KIND_EXPORT:
        return _export_batch_codes()
    qs = PackingBatch.objects.all()
    if kind:
        qs = qs.filter(kind=kind)
    return [b.code for b in qs.order_by("name", "number")]



def _sacks_data_permission(user, report):
    """تعديل «بيانات الشكاير»: رئيس القسم والمدير بس، و3 أيام من تاريخ الإنتاج.

    اليوم الأول هو يوم الإنتاج نفسه، فالمدة = يوم الإنتاج + اليومين اللي بعده.
    """
    if not user.can("set.lists", "edit"):
        return False, "التعديل في بيانات الشكاير لرئيس القسم أو المدير بس"
    if report is None or report.date is None:
        return False, "الطن ملوش تاريخ إنتاج"
    days = (timezone.localdate() - report.date).days
    if days < 0 or days > SACKS_DATA_EDIT_DAYS - 1:
        return False, f"مدة التعديل {SACKS_DATA_EDIT_DAYS} أيام من تاريخ الإنتاج ({report.date:%d/%m/%Y}) خلصت"
    return True, ""



def _batch_names_for(kind):
    """أكواد الباتش المقبولة على الشاشة: كل واحدة وباتشاتها."""
    if kind == "local":
        return _batch_codes("local")
    if kind == "export":
        return _export_batch_codes_all()
    return _batch_codes_with_export()


def _save_sacks_rows(request, back="dcp:packing_sacks_data_local", rule="shift", kind=None):
    """حفظ تعديل الصفوف: رقم الطن والباتش، والطن ده لوحده.

    رقم الطن هو مفتاح الصف، فتغييره معناه إن التعبئة تتنقل للطن الجديد؛
    وبيترفض لو الطن الجديد متعبّى قبل كده أو اتسلّم بجزات.
    """
    indexes = sorted({
        int(key.split("_")[0][3:])
        for key in request.POST
        if key.startswith("row") and key.split("_")[0][3:].isdigit()
    })
    batch_names = _batch_names_for(kind)
    export_instalments = {
        str(line.pk): line
        for line in SalesInstalment.objects.filter(
            notification__kind="export", batch_no__gt=""
        ).select_related("notification")
    }
    # على شاشة تعديل التعبئة مفيش اختيار دفعة: لو الباتش باتش تصدير، الدفعة بتتحدد منه.
    instalment_by_code = _instalment_by_batch_code()
    problems, changes = [], []

    for group_id in indexes:
        group = (
            SackGroup.objects.select_related("source_bag__report", "source_bag__cycle")
            .filter(pk=group_id)
            .first()
        )
        if group is None:
            continue
        current = group.source_bag
        bag_text = (request.POST.get(f"row{group_id}_bag") or "").strip()
        batch = (request.POST.get(f"row{group_id}_batch") or "").strip()
        target = current
        if bag_text and bag_text != str(current.number):
            target, problem = _bag_for_edit(
                bag_text, current.cycle.number if current.cycle_id else ""
            )
            if problem:
                problems.append(f"الطن {current.number}: {problem}")
                continue
            if SackGroup.objects.filter(source_bag=target).exclude(pk=group.pk).exists():
                problems.append(f"الطن {target.number}: متعبّى شكاير قبل كده")
                continue
            if DeliveryLine.objects.filter(bag=target).exists():
                problems.append(f"الطن {target.number}: اتسلّم بجزات قبل كده")
                continue
        instalment = group.instalment
        raw_instalment = (request.POST.get(f"row{group_id}_instalment") or "").strip()
        if raw_instalment:
            instalment = export_instalments.get(raw_instalment)
            if instalment is None:
                problems.append(f"الطن {target.number}: الدفعة مش موجودة.")
                continue
            if (instalment.batch_no or "").strip() != batch:
                problems.append(f"الطن {target.number}: الدفعة مش بتاعة الباتش {batch}.")
                continue
        elif batch != (group.batch_code or ""):
            instalment = instalment_by_code.get(batch)
        # الصف اللي مفيش فيه تغيير بيتخطى زي الأول — حتى لو باتشه القديم مش في اللستة دلوقتي
        if (target.pk == current.pk and batch == (group.batch_code or "")
                and (instalment.pk if instalment else None) == group.instalment_id):
            continue
        # الباتش إجباري دايمًا — لستة فاضية مش عذر
        if not batch:
            problems.append(f"الطن {target.number}: الباتش ناقص")
            continue
        if batch not in batch_names:
            problems.append(f"الطن {target.number}: الباتش {batch} مش في لستة باتشات الشكائر")
            continue
        if (
            DeliveryLine.objects.filter(sack_group=group).exists()
            or DeliveryLine.objects.filter(bag=target).exists()
        ):
            problems.append(
                f"الطن {current.number}: متسلّم — يتفتح بعد الارتجاع أو تعديل التسليم"
            )
            continue
        changes.append((group, target, batch, instalment))

    if rule == "sacks_data":
        for group, target, _batch, _inst in changes:
            for report in {group.source_bag.report_id: group.source_bag.report,
                           target.report_id: target.report}.values():
                ok, why = _sacks_data_permission(request.user, report)
                if not ok:
                    problems.append(f"الطن {target.number}: {why}")

    if problems:
        messages.error(request, _t("مفيش حاجة اتحفظت — ") + " · ".join(problems[:6]))
        stash_post(request, "sacks_data")
        return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")

    blocked = _shift_guard(request, [target for _group, target, _batch, _inst in changes])
    if blocked:
        messages.error(request, blocked)
        return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")

    if changes:
        with transaction.atomic():
            _lock_delivery_tons([target.pk for _group, target, _batch, _inst in changes])
            for group, target, batch, instalment in changes:
                fields = []
                if (group.batch_code or "") != batch:
                    group.packing_batch = "" if instalment is not None else batch
                    fields.append("packing_batch")
                if group.instalment_id != (instalment.pk if instalment is not None else None):
                    group.instalment = instalment
                    fields.append("instalment")
                if target.pk != group.source_bag_id:
                    group.source_bag = target
                    group.classification = target.classification
                    fields += ["source_bag", "classification"]
                if fields:
                    group.save(update_fields=fields)
        messages.success(request, _t("اتحفظ: {a1} صف.").format(a1=len(changes)))
    else:
        messages.info(request, _t("مفيش تغييرات."))
    return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")



@login_required(login_url="dcp:login")
def lists_view(request):
    """قوايم التحميل: العملاء والدول — رئيس القسم أو المدير."""
    if not request.user.can("set.lists", "edit"):
        messages.error(request, _t("قوايم التحميل لرئيس القسم أو المدير."))
        return redirect("dcp:home")

    def _page(posted=None):
        """الصفحة كاملة. لو الإضافة اترفضت، الخانات ترجع باللي اتكتب فيها."""
        return render(request, "dcp/lists.html", {
            "customers": Customer.objects.select_related("country"),
            "countries": Country.objects.all(),
            "posted": posted,
        })

    if request.method == "POST":
        action = request.POST.get("action") or ""
        if action == "customer":
            name = (request.POST.get("customer_name") or "").strip()
            code = (request.POST.get("customer_code") or "").strip()
            country_id = request.POST.get("customer_country") or ""
            if not name:
                messages.error(request, _t("ناقص: اسم العميل"))
                return _page(request.POST)
            else:
                Customer.objects.get_or_create(
                    name=name,
                    defaults={"code": code,
                              "country": Country.objects.filter(pk=country_id).first() if country_id else None},
                )
                messages.success(request, _t("العميل {a1} اتضاف.").format(a1=name))
        elif action == "country":
            name = (request.POST.get("country_name") or "").strip()
            if not name:
                messages.error(request, _t("ناقص: اسم الدولة"))
                return _page(request.POST)
            else:
                Country.objects.get_or_create(name=name)
                messages.success(request, _t("الدولة {a1} اتضافت.").format(a1=name))
        return redirect("dcp:lists")

    return _page()



BATCH_EXPORT_BOX = os.environ.get("DCP_BATCH_EXPORT", "open")



def _export_loaded_tons():
    """أطنان اتحمّلت فعلاً لكل دفعة: البجزة المتجهّزة على الدفعة ولها سطر تحميل."""
    loaded = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded[row["instalment_id"]] = loaded.get(row["instalment_id"], Decimal("0")) + tons
    return loaded



def _export_batch_rows():
    """باتشات التصدير: بتتقرا من الإخطارات، مش بتتكتب.

    الباتش بيتاخد من الدفعة (SalesInstalment.batch_no)، وإخطار ملهوش دفعات
    بياخد باتشه من الإخطار نفسه. الدفعة اللي خلص تحميلها (الباقي صفر) بتخرج.
    """
    loaded = _export_loaded_tons()
    rows = []
    for notification in (
        SalesNotification.objects.filter(kind="export")
        .prefetch_related("instalments")
        .order_by("-number")
    ):
        instalments = list(notification.instalments.all())
        if instalments:
            for line in instalments:
                code = (line.batch_no or "").strip()
                if not code:
                    continue
                remaining = line.quantity - loaded.get(line.pk, Decimal("0"))
                if remaining <= 0:
                    continue
                rows.append({
                    "code": code,
                    "notice": notification.number,
                    "pi": line.pi or "",
                    "remaining": trim_decimal(remaining),
                })
        else:
            code = (notification.batch_no or "").strip()
            if not code:
                continue
            rows.append({
                "code": code,
                "notice": notification.number,
                "pi": notification.pi or "",
                "remaining": trim_decimal(notification.total_quantity or Decimal("0")),
            })
    return rows



def _export_batch_codes():
    """أكواد التصدير اللي شيت التعبئة بيختار منها، من غير تكرار."""
    codes = []
    for row in _export_batch_rows():
        if row["code"] not in codes:
            codes.append(row["code"])
    return codes



def _batch_rows(kind):
    """صف لكل بادئة: كود الرقم الأول وكود الرقم التاني جنب بعض في نفس الصف."""
    grouped = OrderedDict()
    for batch in PackingBatch.objects.filter(kind=kind).order_by("created_at", "pk"):
        grouped.setdefault(batch.name, []).append(batch)
    rows = []
    for name, batches in grouped.items():
        codes = [batch.code for batch in batches]
        rows.append({
            "name": name,
            "first": codes[0] if codes else "",
            "second": codes[1] if len(codes) > 1 else "",
            "extra": codes[2:],
        })
    return rows



def _batch_boxes():
    """الخانات اللي بتتعرض في الصفحة: المحلي بتتكتب، والتصدير بتتقرا من الإخطارات."""
    return [
        {
            "kind": PackingBatch.BATCH_KIND_LOCAL,
            "title": _t("محلي"),
            "rows": _batch_rows(PackingBatch.BATCH_KIND_LOCAL),
            "box": PackingBoxNumbers.load(PackingBatch.BATCH_KIND_LOCAL),
            "closed": False,
            "editable": True,
        },
        {
            "kind": PackingBatch.BATCH_KIND_EXPORT,
            "title": _t("تصدير"),
            "derived_rows": _export_batch_rows(),
            "closed": False,
            "editable": False,
        },
    ]



@login_required(login_url="dcp:login")
def packing_batches(request):
    """باتشات الشكائر: صفحة فيها خانتين — محلي وتصدير — وكل واحدة بتفتح صفحتها."""
    if not request.user.can("set.lists", "edit"):
        messages.error(request, _t("باتشات الشكائر لرئيس القسم أو المدير."))
        return redirect("dcp:home")
    local_rows = _batch_rows(PackingBatch.BATCH_KIND_LOCAL)
    return render(request, "dcp/packing_batches_home.html", {
        "local_stems": len(local_rows),
        "local_codes": len(_batch_codes(PackingBatch.BATCH_KIND_LOCAL)),
        "export_rows": len(_export_batch_rows()),
    })



@login_required(login_url="dcp:login")
def packing_batches_export(request):
    """خانة التصدير: باتشات بتتقرا من إخطارات التصدير — عرض بس، مفيش كتابة."""
    if not request.user.can("set.lists", "edit"):
        messages.error(request, _t("باتشات الشكائر لرئيس القسم أو المدير."))
        return redirect("dcp:home")
    return render(request, "dcp/packing_batches_export.html", {
        "rows": _export_batch_rows(),
    })



@login_required(login_url="dcp:login")
def packing_batches_local(request):
    """خانة المحلي: لستة الباتشات اللي شيت التعبئة بيختار منها — إضافة وتعديل."""

    if not request.user.can("set.lists", "edit"):
        messages.error(request, _t("باتشات الشكائر لرئيس القسم أو المدير."))
        return redirect("dcp:home")

    kinds = dict(PackingBatch.BATCH_KIND_CHOICES)

    def _page(posted=None):
        """الصفحة كاملة. لو الإضافة اترفضت، الخانات ترجع باللي اتكتب فيها."""
        return render(request, "dcp/packing_batches_local.html", {
            "batches_local": PackingBatch.objects.filter(kind=PackingBatch.BATCH_KIND_LOCAL).order_by("name", "number"),
            "batches_export": PackingBatch.objects.filter(kind=PackingBatch.BATCH_KIND_EXPORT).order_by("name", "number"),
            "batches_none": PackingBatch.objects.filter(kind="").order_by("name"),
            "kind_choices": PackingBatch.BATCH_KIND_CHOICES,
            "export_box": BATCH_EXPORT_BOX,
            "grouped": [_batch_boxes()[0]],
            "posted": posted,
        })

    if request.method == "POST":
        action = request.POST.get("action") or ""
        name = (request.POST.get("batch_name") or "").strip()
        kind = request.POST.get("kind") or ""
        if kind not in kinds:
            kind = ""
        number = (request.POST.get("batch_number") or "").strip()
        box = PackingBoxNumbers.load(kind) if kind else None
        if (
            kind == PackingBatch.BATCH_KIND_EXPORT
            and action in ("batch", "box_numbers", "stem_edit", "stem_delete")
        ):
            messages.error(
                request, _t("خانة التصدير بتتقرا من الإخطارات — مفيش إضافة ولا تعديل فيها."))
            return _page(request.POST)
        posted = [
            (request.POST.get("number_1") or "").strip(),
            (request.POST.get("number_2") or "").strip(),
        ]
        if action == "box_numbers" and box is not None:
            if any(n and not n.isdigit() for n in posted):
                messages.error(request, _t("أرقام الخانة أرقام بس."))
            else:
                box.number_1, box.number_2 = posted
                box.save(update_fields=["number_1", "number_2", "updated_at"])
                messages.success(request, _t("أرقام {a1} اتحفظت: {a2}").format(a1=kinds.get(kind, ''), a2=' '.join(box.numbers()) or '—'))
        elif action == "batch":
            numbers = [n for n in posted if n]
            if not name or not numbers:
                messages.error(request, _t("ناقص: بادئة الباتش ورقمه"))
            elif not kind:
                messages.error(request, _t("النوع مش محدد."))
            elif any(not n.isdigit() for n in numbers):
                messages.error(request, _t("أرقام الخانة أرقام بس."))
            else:
                # أرقام الخانة بتفضل مكانها، فكل اسم بعد كده بياخدها زي ما هي.
                box.number_1, box.number_2 = posted
                box.save(update_fields=["number_1", "number_2", "updated_at"])
                added, skipped = [], []
                for num in numbers:
                    code = f"{name}{num}"
                    if PackingBatch.code_taken(code):
                        skipped.append(code)
                        continue
                    batch = PackingBatch.objects.create(
                        name=name, number=num, kind=kind, created_by=request.user
                    )
                    added.append(batch.code)
                if added:
                    messages.success(
                        request, _t("اتضاف في {a1}: {a2}").format(a1=kinds.get(kind, ''), a2=' · '.join(added)),
                    )
                if skipped:
                    messages.error(request, _t("موجود في اللستة أصلاً: {a1}").format(a1=' · '.join(skipped)))
        elif action == "stem_delete":
            stem = (request.POST.get("stem") or "").strip()
            batches = list(PackingBatch.objects.filter(kind=kind, name=stem)) if stem else []
            if not batches:
                messages.error(request, _t("الباتش مش موجود."))
            else:
                codes = [batch.code for batch in batches]
                # الباتش مربوط بأطنان متعبّية بالنص — بنرفض الحذف بدل ما نسيب صفوف معلّقة.
                used = list(
                    SackGroup.objects.filter(packing_batch__in=codes)
                    .select_related("source_bag")
                    .values_list("source_bag__number", flat=True)[:8]
                )
                total = SackGroup.objects.filter(packing_batch__in=codes).count()
                if used:
                    numbers = " · ".join(str(n) for n in used)
                    more = f" وغيرهم ({total} طن)" if total > len(used) else ""
                    messages.error(
                        request,
                        _t("الباتش {stem} مستخدم في {total} طن: {numbers}{more} — مش هينشال. "
                           "غيّر باتش الأطنان دي الأول من بيانات الوردية أو بيانات الشكاير.").format(
                            stem=stem, total=total, numbers=numbers, more=more,
                        ),
                    )
                else:
                    for batch in batches:
                        batch.delete()
                    messages.success(request, _t("الباتش {a1} اتشال من اللستة ({a2}).").format(a1=stem, a2=' · '.join(codes)))
        elif action == "stem_edit":
            old_stem = (request.POST.get("stem") or "").strip()
            new_stem = (request.POST.get("new_stem") or "").strip()
            batches = list(PackingBatch.objects.filter(kind=kind, name=old_stem)) if old_stem else []
            if not batches:
                messages.error(request, _t("الباتش مش موجود."))
            elif not new_stem:
                messages.error(request, _t("اكتب اسم الباتش."))
            else:
                taken = [
                    batch.code for batch in batches
                    if PackingBatch.code_taken(f"{new_stem}{batch.number}", exclude_pk=batch.pk)
                ]
                if taken:
                    messages.error(request, _t("موجود في اللستة أصلاً: {a1}").format(a1=' · '.join(taken)))
                elif new_stem == old_stem:
                    messages.info(request, _t("مفيش تغيير."))
                else:
                    codes = []
                    for batch in batches:
                        batch.name = new_stem
                        batch.save(update_fields=["name"])
                        codes.append(batch.code)
                    messages.success(request, _t("الباتش {a1} بقى {a2}: {a3}").format(a1=old_stem, a2=new_stem, a3=' · '.join(codes)))
        return _page(request.POST)

    return _page()

