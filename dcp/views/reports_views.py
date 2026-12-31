"""reports_views: moved verbatim out of dcp/views.py."""

from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.db.models import Max
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t
from django.utils.translation import gettext_lazy as _l
from dcp import exports, pdf, production, reports as report_bodies, rotation
from dcp.classification import classify_bag, compose_codes, evaluate, height_for_pick, missing_reasons
from dcp.exports import classify_workbook
from dcp.models import ExportBagsLoading, LoadingLine, Preparation, PROPERTIES, SILO_CHOICES, Bag, Cycle, DcpReport, Reason, SampleGroup, trim_decimal
from .common_views import _shift_report, _day_shift, _report_or_current
from .loading_views import LOADING_SECTION_LIST


@login_required(login_url="dcp:login")
def classify_xlsx(request):
    """تنزيل شيت التصنيف — نفس صفوف الشاشة ونفس أعمدةها."""
    report = _report_or_current(request)
    content = classify_workbook(report)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="dcp-sheet-{report.code}.xlsx"'
    return response



@login_required(login_url="dcp:login")
def classify_pdf(request):
    """تنزيل شيت التصنيف PDF — نفس صفوف الشاشة ونفس أعمدةها."""
    report = _report_or_current(request)
    content = pdf.bags_pdf([report])
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="dcp-sheet-{report.code}.pdf"'
    return response



@login_required(login_url="dcp:login")
def report_current(request):
    """بيانات الوردية: بتفتح على وردية الحساب الحالية من غير ما حد يختار."""
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    return redirect("dcp:report_detail", report.pk)



@login_required(login_url="dcp:login")
def report_list(request):
    reports = DcpReport.objects.select_related("created_by").order_by("-date", "-shift_no")
    q = request.GET
    if q.get("date_from"):
        reports = reports.filter(date__gte=q["date_from"])
    if q.get("date_to"):
        reports = reports.filter(date__lte=q["date_to"])
    return render(request, "dcp/reports.html", {
        "reports": reports[:200],
        "filters": q,
        "can_manage": request.user.can("set.lists", "edit"),
    })



@login_required(login_url="dcp:login")
def report_new(request):
    """يفتح وردية. المجموعة والخانة بيتحددوا من الساعة — مش باختيار يدوي."""
    current = rotation.shift_at(timezone.now())

    if request.method == "POST":
        try:
            report, created = DcpReport.objects.get_or_create(
                date=current["date"],
                shift_no=current["slot"],
                shift_group=current["group"],
                defaults={"cycle_day": current.get("cycle_day"),
                          "created_by": request.user},
            )
        except (ValueError, IntegrityError):
            messages.error(request, _t("الوردية دي مسجّلة قبل كده بنفس اليوم."))
            return render(request, "dcp/report_new.html", {"shift": current})

        if not created:
            messages.info(request, _t("التقرير موجود، فتحناه لك."))
        return redirect("dcp:report_detail", report_id=report.pk)

    return render(request, "dcp/report_new.html", {"shift": current})



@login_required(login_url="dcp:login")
def report_detail(request, report_id):
    report = get_object_or_404(DcpReport, pk=report_id)
    last_cycle = Cycle.objects.order_by("-number").first() or Cycle.default()
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    window = rotation.window_text(request.user, report)

    if request.method == "POST":
        # كل كتابة على الوردية بتتحقق من الدور والوقت هنا، مش في الواجهة بس.
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect("dcp:report_detail", report_id=report.pk)

        action = request.POST.get("action") or ""

        if action == "update_group":
            return _update_group(request, report)

        if action == "delete_group":
            group = get_object_or_404(SampleGroup, pk=request.POST.get("group_id"), report=report)
            try:
                with transaction.atomic():
                    # البجزات بتمشي مع المجموعة — مفيش بجزة تفضل من غير أب.
                    for bag in list(group.bags.all()):
                        bag.delete()
                    group.delete()
            except ProtectedError:
                messages.error(
                    request,
                    _t("مش ممكن الحذف: في حركات (تحميل أو تجهيز أو تسليم أو شكاير) مربوطة بأرقام البجزات دي."),
                )
                return redirect("dcp:report_detail", report_id=report.pk)
            messages.success(request, _t("المجموعة اتشالت."))
            return redirect("dcp:report_detail", report_id=report.pk)

        if action == "delete_report":
            try:
                report.delete()
            except ProtectedError:
                messages.error(
                    request,
                    _t("مش ممكن حذف الوردية: في حركات (تحميل أو تجهيز أو تسليم أو شكاير) مربوطة بأرقامها."),
                )
                return redirect("dcp:report_detail", report_id=report.pk)
            messages.success(request, _t("الوردية اتشالت بكل اللي فيها."))
            return redirect("dcp:reports")

    groups = report.groups.select_related("cycle", "rc_reason", "wc_reason").prefetch_related(
        "bags__rc_reason", "bags__wc_reason", "bags__physical_cause"
    )
    from dcp.models import ChemistryEdit, NoteEdit
    edits_by_group = {}
    for edit in NoteEdit.objects.filter(group__report=report).select_related("edited_by").order_by("-edited_at", "-id"):
        edits_by_group.setdefault(edit.group_id, []).append(edit)
    chem_by_group = {}
    for edit in ChemistryEdit.objects.filter(group__report=report).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_by_group.setdefault(edit.group_id, []).append(edit)
    group_rows = []
    for group in groups:
        trail = edits_by_group.get(group.pk, [])
        chemical, detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        group_rows.append({
            "group": group,
            "bags": list(group.bags.all()),
            "detail": detail,
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "note_edit": trail[0] if trail else None,
            "note_edits": trail,
            "chem_edits": chem_by_group.get(group.pk, []),
        })

    orphans = report.bags.filter(group__isnull=True)

    context = {
        "report": report,
        "group_rows": group_rows,
        "orphans": orphans,
        "cycles": Cycle.objects.order_by("number"),
        "last_cycle": last_cycle,
        "next_number": _next_number(last_cycle),
        "silos": SILO_CHOICES,
        "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
        "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
        "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
        "batches": report.batches.all(),
        "can_manage": request.user.can("set.lists", "edit"),
        "properties": PROPERTIES,
        "edit_open": can_edit,
        "edit_reason": cannot_reason,
        "edit_window": window,
    }
    return render(request, "dcp/report_detail.html", context)



def _next_number(cycle):
    if cycle is None:
        return 1
    last = Bag.objects.filter(cycle=cycle).aggregate(Max("number"))["number__max"] or 0
    return last + 1



def _update_group(request, report):
    """حفظ بجزات مجموعة واحدة مرة واحدة، مع رسالة باللي ناقص لكل بجزة."""
    group = get_object_or_404(SampleGroup, pk=request.POST.get("group_id"), report=report)
    bags = list(group.bags.all())
    problems = []
    changed = []

    for bag in bags:
        prefix = f"bag-{bag.pk}-"
        silo = (request.POST.get(prefix + "silo") or "").strip()
        pick = (request.POST.get(prefix + "pick") or "").strip().upper()
        physical_id = request.POST.get(prefix + "physical") or None
        override = (request.POST.get(prefix + "override") or "").strip()
        is_im = request.POST.get(prefix + "im") == "on"

        p2o5 = group.p2o5
        yg_branch = p2o5 is not None and p2o5 > Decimal("40.5")
        if yg_branch:
            pick = pick if pick in ("Y", "G") else "Y"
        else:
            pick = ""
        height = height_for_pick(pick)

        bag.silo = silo or bag.silo
        bag.height_pick = pick
        bag.height_cm = None
        bag.physical_cause_id = physical_id
        bag.classification_override = override
        bag.is_im = is_im

        classification = classify_bag(bag)
        bag.classification = classification
        # R-C و W-C بيتحسبوا من الكيمياء + علامات عناصر التحليل، مش إدخال يدوي.
        from dcp import items as item_tools

        extra_levels, extra_values = item_tools.bag_extra(bag)
        bag.rc_codes, bag.wc_codes = compose_codes(
            group.values, height, bag.im_mark, bag.over_mark, bag.color_mark,
            extra=extra_values, extra_levels=extra_levels,
        )

        missing = missing_reasons(bag, classification)
        if missing:
            problems.append(f"{bag.label}: ناقص " + "، ".join(missing))
        else:
            changed.append(bag)

    if problems:
        messages.error(
            request, _t("الحفظ اترفض — ") + " · ".join(problems),
        )
        return redirect("dcp:report_detail", report_id=report.pk)

    with transaction.atomic():
        for bag in changed:
            bag.save()
    messages.success(request, _t("بجزات {a1} اتحفظت ({a2} بجزة).").format(a1=group.code, a2=len(changed)))
    return redirect("dcp:report_detail", report_id=report.pk)



REPORT_LIST = [
    ("production-bags", _l("تقرير إنتاج البجزات")),
    ("sacks-delivery-prep", _l("تقرير تعبئة الشكاير والتسليمات والتجهيزات")),
    ("loadings", _l("تقرير التحميلات")),
    ("quantities", _l("تقرير كميات")),
    ("day-analysis", _l("تقرير تحليل بيانات اليوم")),
]



@login_required(login_url="dcp:login")
def reports_hub(request):
    """التقارير: خمسة تقارير، كل واحد صفحة لوحده."""
    return render(request, "dcp/reports_hub.html", {
        "reports": REPORT_LIST,
        "day": _day_shift(),
    })



def _report_choice(request):
    """الوردية اللي التقرير بيتحسب عليها: اللي في الرابط، وإلا وردية الساعة.

    لو الوردية الحالية لسه ما اتفتحتش، بيرجع None — والتقرير بيبان فاضي بدل
    ما الصفحة تفتح وردية من غير ما حد يطلب.
    """
    chosen = (request.GET.get("report") or "").strip()
    if chosen.isdigit():
        picked = DcpReport.objects.filter(pk=chosen).first()
        if picked is not None:
            return picked
    current = rotation.shift_at(timezone.now())
    return DcpReport.objects.filter(
        date=current["date"], shift_no=current["slot"], shift_group=current["group"]
    ).first()


def _shift_choices(report):
    """آخر عشر ورديات لاختيار التقرير عليها."""
    choices = list(DcpReport.objects.order_by("-date", "-shift_no", "-shift_group")[:10])
    if report is not None and all(item.pk != report.pk for item in choices):
        choices.insert(0, report)
    return choices


def _shift_label(report, day):
    """«مصنع DCP · وردية B-1 · 31/12/2026» — هيدر الشاشة والملف."""
    when = report.date.strftime("%d/%m/%Y") if report is not None else day["date"].strftime("%d/%m/%Y")
    if report is None:
        return f"{_t('مصنع DCP')} · {_t('مفيش وردية مفتوحة')} · {when}"
    return f"{_t('مصنع DCP')} · {_t('وردية')} {report.code} · {when}"


def _report_export(request, section, kind):
    """تصدير تقرير — إكسل أو PDF — بنفس أرقام الشاشة."""
    name = dict(REPORT_LIST).get(section)
    if name is None:
        raise Http404("لا يوجد شيء هنا.")
    name = _t(name)
    day = _day_shift()
    report = _report_choice(request)
    blocks = report_bodies.build(section, report, day)
    subtitle = _shift_label(report, day)
    stamp = (report.date if report is not None else day["date"]).strftime("%Y%m%d")
    base = f"dcp-report-{section}-{stamp}"

    if kind == "pdf":
        content = pdf.report_pdf(name, blocks, subtitle=subtitle)
        content_type = "application/pdf"
        filename = base + ".pdf"
    else:
        content = exports.report_workbook(name, blocks, subtitle=subtitle)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = base + ".xlsx"

    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="dcp:login")
def reports_section_xlsx(request, section):
    return _report_export(request, section, "xlsx")


@login_required(login_url="dcp:login")
def reports_section_pdf(request, section):
    return _report_export(request, section, "pdf")


@login_required(login_url="dcp:login")
def reports_section(request, section):
    """تقرير: أرقام الوردية المختارة من السجلات، مع تصدير إكسل و PDF."""
    name = dict(REPORT_LIST).get(section)
    if name is None:
        messages.error(request, _t("التقرير ده مش موجود."))
        return redirect("dcp:reports")
    if section == "loadings":
        # تقرير التحميلات: نفس الستة أقسام بالترتيب والاسم، وكل قسم تقريره لوحده
        return render(request, "dcp/reports_loading_hub.html", {
            "sections": [(key, _t(label)) for key, label in LOADING_SECTION_LIST],
            "day": _day_shift(),
        })
    day = _day_shift()
    report = _report_choice(request)
    return render(request, "dcp/reports_section.html", {
        "section_name": name,
        "section": section,
        "day": day,
        "report": report,
        "shift_choices": _shift_choices(report),
        "blocks": report_bodies.build(section, report, day),
        "shift_label": _shift_label(report, day),
        "export_xlsx": reverse("dcp:reports_section_xlsx", kwargs={"section": section}),
        "export_pdf": reverse("dcp:reports_section_pdf", kwargs={"section": section}),
    })



@login_required(login_url="dcp:login")
def reports_loading_section(request, section):
    """تقرير قسم من قائمة التحميل: بيانات القسم في اليوم والوردية، أو صفحة فاضية لحد ما القسم يتبني."""
    name = dict(LOADING_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:reports_section", section="loadings")
    name = _t(name)
    day = _day_shift()
    report, _shift = _shift_report(timezone.now())
    context = {
        "section_name": name,
        "section": section,
        "day": day,
        "slips": [],
        "totals": None,
    }
    if section == "bags-export":
        slips = ExportBagsLoading.objects.filter(section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")
        if report is not None:
            slips = slips.filter(report=report)
        else:
            slips = slips.filter(date=day["date"])
        slips = list(slips.order_by("created_at"))

        loaded_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
        prepared = {}
        for prep in Preparation.objects.filter(
            section="bags_export", instalment_id__in=[slip.instalment_id for slip in slips]
        ).select_related("bag__cycle"):
            prepared.setdefault(prep.instalment_id, []).append({
                "number": prep.bag.number,
                "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
                "weight": trim_decimal(Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")),
                "batch": prep.packing_batch,
                "loaded": prep.bag_id in loaded_ids,
            })
        for slip in slips:
            slip.bag_rows = prepared.get(slip.instalment_id, [])
        context["slips"] = slips
        context["totals"] = {
            "lists": len(slips),
            "containers": sum(slip.containers_total for slip in slips),
            "bags": sum(len(slip.bag_rows) for slip in slips),
            "net": trim_decimal(
                sum((row.net_wt or Decimal("0")) for slip in slips for row in slip.containers.all())
            ),
        }
    context["report"] = report
    context["blocks"] = report_bodies.build("loadings", report, day)
    context["shift_label"] = _shift_label(report, day)
    context["shift_choices"] = _shift_choices(report)
    context["export_xlsx"] = reverse("dcp:reports_loading_section_xlsx", kwargs={"section": section})
    context["export_pdf"] = reverse("dcp:reports_loading_section_pdf", kwargs={"section": section})
    return render(request, "dcp/reports_loading_section.html", context)


def _loading_export(request, section, kind):
    """تصدير قسم من تقرير التحميلات — بنفس الأرقام اللي على الشاشة."""
    name = dict(LOADING_SECTION_LIST).get(section)
    if name is None:
        raise Http404("لا يوجد شيء هنا.")
    name = _t(name)
    day = _day_shift()
    report = _report_choice(request)
    blocks = report_bodies.build("loadings", report, day)
    subtitle = _shift_label(report, day)
    stamp = (report.date if report is not None else day["date"]).strftime("%Y%m%d")
    base = f"dcp-report-loadings-{section}-{stamp}"

    if kind == "pdf":
        content = pdf.report_pdf(name, blocks, subtitle=subtitle)
        content_type = "application/pdf"
        filename = base + ".pdf"
    else:
        content = exports.report_workbook(name, blocks, subtitle=subtitle)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = base + ".xlsx"

    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="dcp:login")
def reports_loading_section_xlsx(request, section):
    return _loading_export(request, section, "xlsx")


@login_required(login_url="dcp:login")
def reports_loading_section_pdf(request, section):
    return _loading_export(request, section, "pdf")

