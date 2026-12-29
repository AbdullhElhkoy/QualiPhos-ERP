"""production_views: moved verbatim out of dcp/views.py."""

import re
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils.translation import gettext as _t
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from dcp import pdf, production, rotation
from dcp.classification import compose_codes, evaluate, final_classification, height_for_pick, white_locked
from dcp.exports import all_bags_workbook
from dcp.models import CNumberSettings, PROPERTIES, SILO_CHOICES, Bag, Cycle, DcpReport, Reason, SampleGroup, trim_decimal


def _grid_cycle_and_start():
    """الدورة ورقم أول بجزة اللي الشبكة هتفتح بيهم.

    الترقيم بيتقسم زي `production.save_rows` بالظبط: آخر رقم في العدّاد + 1،
    ولو عدّى آخر رقم في الخطوة، الدورة اللي بعدها من 1. يعني لو آخر حفظ وقف
    على 10000، الهيدر بيفتح على الدورة الجديدة من 1 — مش على الدورة القديمة
    برقم عدّى الخطوة.
    """
    counter = CNumberSettings.load()
    step = int(counter.tons_per_step or 10000) or 10000
    base = int(counter.current_number or 1)
    raw = max(
        int(counter.tons_counted or 0) + 1,
        production.next_number(Cycle.get_or_create_number(base)),
    )
    rolls, offset = divmod(raw - 1, step)
    cycle = Cycle.get_or_create_number(base + rolls)
    # لو الدورة الجديدة فيها بجزات مسجلة بالفعل، نكمل بعد آخر رقم فيها.
    return cycle, max(offset + 1, production.next_number(cycle))



@login_required(login_url="dcp:login")
def production_grid(request):
    """شاشة إنتاج البجزات: 10 صفوف، لصق من الإكسل، وحفظ واحد للكل."""
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    if report.cycle_day is None and current.get("cycle_day"):
        report.cycle_day = current["cycle_day"]
        report.save(update_fields=["cycle_day"])

    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    can_edit_note = rotation.can_edit_chemical_note(request.user, report)
    window = rotation.window_text(request.user, report)

    # رقم C = العدّاد: بيتقرأ من الإعداد، مش من آخر دورة اتسجلت.
    last_cycle, start_number = _grid_cycle_and_start()

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect("dcp:production")

        cycle_number = (request.POST.get("cycle") or "").strip()
        try:
            cycle_no = int(cycle_number) if cycle_number else last_cycle.number
        except ValueError:
            messages.error(request, _t("رقم الدورة مش رقم."))
            return redirect("dcp:production")

        cycle = Cycle.get_or_create_number(cycle_no)
        rows = production.read_rows(request.POST)
        next_step = (request.POST.get("next") or "classify").strip()
        detailed = [row for row in rows if production.row_has_details(row)]

        # زر «التصنيف» بيودّي لشاشة التصنيف على طول. لو الشبكة فاضية من التحاليل،
        # مفيش حاجة جديدة تتحفظ — والوردية اللي فيها بجزات محفوظة لازم تتفتح عشان
        # يكمّل تصنيفها. زر «حفظ» بس هو اللي بيقول له اللي ناقص.
        if not detailed and next_step != "stay":
            return redirect("dcp:production_classify")

        if not detailed:
            messages.error(
                request,
                _t("مفيش حاجة اتحفظت — مفيش تحاليل في أي صف. اكتب السايلو والتحاليل "
                   "(M.C، P2O5، F، Cl، Ca) في الصف الأول على الأقل، وبعدها اضغط التصنيف."),
            )
            return render(request, "dcp/production.html", {
                "rows": rows,
                "cycle_number": cycle_no,
                "last_cycle": last_cycle,
                "shift": current,
                "report": report,
                "can_edit": can_edit,
                "edit_reason": cannot_reason,
                "window": window,
                "next_number": production.next_number(cycle),
                "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
                "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
                "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
                "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
                "silos": SILO_CHOICES,
                "properties": PROPERTIES,
                "max_rows": production.MAX_ROWS,
                "saved_errors": True,
            })

        prepared, problems = production.validate_rows(detailed, cycle, current["date"])
        if problems:
            messages.error(request, _t("مفيش حاجة اتحفظت — ") + production.problems_text(problems))
            return render(request, "dcp/production.html", {
                "rows": rows,
                "cycle_number": cycle_no,
                "last_cycle": last_cycle,
                "shift": current,
                "report": report,
                "can_edit": can_edit,
                "edit_reason": cannot_reason,
                "window": window,
                "next_number": production.next_number(cycle),
                "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
                "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
                "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
                "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
                "silos": SILO_CHOICES,
                "properties": PROPERTIES,
                "max_rows": production.MAX_ROWS,
                "saved_errors": True,
            })

        saved = production.save_rows(report, prepared, cycle, request.user)
        total = sum(len(group.bags.all()) for group in saved)
        # الحفظ ممكن يعدّي من دورة لدورة، فبنقول كل الدورات اللي اتكتبت.
        codes = []
        for group in saved:
            if group.cycle.code not in codes:
                codes.append(group.cycle.code)
        cycle_text = codes[0] if len(codes) == 1 else "دورات " + " و".join(codes)
        if next_step == "stay":
            messages.success(
                request, _t("اتحفظت {a1} عينة و{a2} بجزة على الوردية {a3} — {a4}.").format(a1=len(saved), a2=total, a3=report.code, a4=cycle_text),
            )
            return redirect("dcp:production")
        messages.success(
            request,
            _t("اتحفظت {s} عينة و{t} بجزة على الوردية {code} — {cycle}. دلوقتي صنّف كل بجزة.").format(
                s=len(saved), t=total, code=report.code, cycle=cycle_text,
            ),
        )
        return redirect("dcp:production_classify")

    # عدد الصفوف مبقاش بيتسأل: الشيت بيفتح بـSAMPLES_DEFAULT صف والصفوف بتزيد لوحدها.
    rows = production.prefill_rows(
        production.SAMPLES_DEFAULT, start_number, shift_group=current["group"]
    )
    return render(request, "dcp/production.html", {
        "can_set_cycle": getattr(request.user, "role", "") == "manager",
        "rows": rows,
        "cycle_number": last_cycle.number,
        "last_cycle": last_cycle,
        "shift": current,
        "report": report,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "next_number": start_number,
        "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
        "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
        "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
        "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
        "silos": SILO_CHOICES,
        "properties": PROPERTIES,
        "max_rows": production.MAX_ROWS,
    })



ALL_BAGS_CHEM = (
    ("mc", "MC", "M.C"),
    ("p2o5", "P2O5", "P2O5"),
    ("f_ppm", "F", "F"),
    ("cl", "CL", "Cl"),
    ("bd", "BD", "B.D"),
    ("ca", "CA", "Ca"),
)



ALL_BAGS_PER_PAGE = 120



def _chem_value(value):
    """رقم التحليل زي ما بيتكتب في الخانة — فاضي لو مفيش قيمة."""
    if value is None:
        return ""
    return f"{value.normalize():f}"



def _save_all_bags(request):
    """حفظ شاشة «كل البجزات»: تحاليل الممثلة وملاحظاتها، وعلامات بجزاتها.

    الاتجاه واحد: تعديل الممثلة بينزل على بجزاتها ويعيد تصنيفهم، وتعديل
    البجزة (علامات، ارتفاع، ملاحظة) ما بيلمسش تحاليل العينة.
    """
    page_no = request.POST.get("page") or "1"
    if not page_no.isdigit():
        page_no = "1"

    group_ids = set()
    bag_ids = set()
    for key in request.POST:
        match = re.match(r"^group(\d+)_(mc|p2o5|f_ppm|cl|bd|ca|note)$", key)
        if match:
            group_ids.add(int(match.group(1)))
        match = re.match(r"^bag(\d+)_(im|over|color|pick|open_note|mc|p2o5|f_ppm|cl|bd|ca)$", key)
        if match:
            bag_ids.add(int(match.group(1)))

    problems = []
    saved_samples = 0
    reclassified = 0

    groups = list(SampleGroup.objects.filter(pk__in=group_ids).select_related("report"))
    report_allowed = {}
    for group in groups:
        if group.report_id not in report_allowed:
            report_allowed[group.report_id] = rotation.can_edit(request.user, group.report)
        allowed, reason = report_allowed[group.report_id]
        if not allowed:
            problems.append(f"العينة {group.code}: {reason}")

    # الممثلة اللي تحاليلها اتغيّرت بس: الصفوف اللي زي ما هي ما بتبعتش حاجة،
    # فممثلة ناقصة تحاليل ما بتوقفش الحفظ كل مرة.
    chem_post = {}
    edited_groups = []
    for group in groups:
        if not report_allowed.get(group.report_id, (False, ""))[0]:
            continue
        posted = {
            field: (request.POST.get(f"group{group.pk}_{field}") or "").strip()
            for field, _code, _label in ALL_BAGS_CHEM
        }
        changed = False
        for field, _code, _label in ALL_BAGS_CHEM:
            raw = posted[field].replace(",", ".")
            stored = getattr(group, field)
            if raw == "":
                changed = changed or stored is not None
                continue
            try:
                value = Decimal(raw)
            except (InvalidOperation, ValueError):
                changed = True
                continue
            if stored is None or value != stored:
                changed = True
        allow_note = rotation.can_edit_chemical_note(request.user, group.report)
        note = request.POST.get(f"group{group.pk}_note")
        note_changed = note is not None and allow_note and group.note != note.strip()[:200]
        if not changed and not note_changed:
            continue
        if changed:
            for field, _code, _label in ALL_BAGS_CHEM:
                chem_post[f"group{group.pk}_{field}"] = posted[field]
        if note is not None and allow_note:
            chem_post[f"group{group.pk}_note"] = note
        edited_groups.append(group)

    saved_reports = set()
    for report_id in {group.report_id for group in edited_groups}:
        report = DcpReport.objects.filter(pk=report_id).first()
        if report is None:
            continue
        found = production.save_group_edits(
            report, chem_post,
            allow_note=rotation.can_edit_chemical_note(request.user, report),
            user=request.user,
        )
        if found:
            problems.extend(found)
        else:
            saved_reports.add(report_id)
            saved_samples += sum(1 for group in edited_groups if group.report_id == report_id)
    # النتيجة بتتحسب من جديد بس للممثلة اللي تحاليلها اتحفظت فعلًا.
    for group in edited_groups:
        if group.report_id in saved_reports:
            reclassified += production.reclassify_bags(group)

    # علامات وارتفاع وملاحظات البجزات — للصفوف اللي اتبعتت بس.
    bags = list(
        Bag.objects.filter(pk__in=bag_ids).select_related("report", "group", "cycle")
    )
    allowed_bags = []
    for bag in bags:
        allowed, reason = rotation.can_edit(request.user, bag.report)
        if allowed:
            allowed_bags.append(bag)
        else:
            problems.append(f"البجزة {bag.silo} {bag.number}: {reason}")
    saved_bags, bag_problems = production.save_bags_marks(
        allowed_bags, request.POST, allow_note=True, user=request.user
    )
    problems.extend(bag_problems)

    if saved_bags or saved_samples:
        messages.success(request, _t("اتحفظ: {a1} ممثلة، {a2} بجزة.").format(a1=saved_samples, a2=saved_bags))
    if reclassified:
        messages.info(request, _t("{a1} بجزة اتغيّر تصنيفها مع تحاليل ممثلتها.").format(a1=reclassified))
    for problem in problems[:6]:
        messages.error(request, problem)
    return redirect(f"{reverse('dcp:all_bags')}?page={page_no}")



@login_required(login_url="dcp:login")
def all_bags(request):
    """كل البجزات: شيت واحد بكل بجزات المصنع، بنفس شكل «بجزات الوردية».

    من غير فلتر: كل اللي اتسجل من الأقدم للأحدث. صف العينة الممثلة فوق
    بجزاتها بتحاليلها ونتيجتها وملاحظتها الكيميائية، وكل بجزة صف لوحدها
    بعلاماتها وارتفاعها وملاحظاتها. الاتجاه واحد: العينة ← البجزات.
    """
    if request.method == "POST":
        return _save_all_bags(request)

    qs = Bag.objects.select_related("report", "cycle", "group").order_by("created_at", "number")
    totals = qs.aggregate(count=Count("id"), kg=Sum("weight_kg"))
    page = Paginator(qs, ALL_BAGS_PER_PAGE).get_page(request.GET.get("page"))
    page_bags = list(page.object_list)

    can_edit_note = rotation.can_edit_chemical_note(request.user)
    report_allowed = {}

    def allowed_for(report):
        if report.pk not in report_allowed:
            report_allowed[report.pk] = rotation.can_edit(request.user, report)
        return report_allowed[report.pk][0]

    # الارتفاع بيظهر بس لما التصنيف النهائي يطلع أصفر أو أخضر — زي شاشة الوردية.
    for bag in page_bags:
        values = bag.values
        final_class = final_classification(
            values, height_for_pick(bag.height_pick),
            bag.im_mark, bag.over_mark, bag.color_mark,
        )
        bag.yg_branch = final_class in ("Y", "G")
        # «الأبيض» مقفول طول ما البجزة حمرا لأي سبب، إلا لو الأحمر جه من
        # علامة R في IM/OVER/COLOR والكيمياء سليمة.
        bag.white_locked = white_locked(
            values, None, bag.im_mark, bag.over_mark, bag.color_mark,
            bag.classification, bag.classification_override or "",
        )

    rows = []
    orphans = []
    by_group = OrderedDict()
    for bag in page_bags:
        if bag.group_id is None:
            bag.can_edit_row = allowed_for(bag.report)
            orphans.append(bag)
        else:
            by_group.setdefault(bag.group_id, []).append(bag)

    group_ids = list(by_group.keys())
    from dcp.models import ChemistryEdit, NoteEdit
    latest_note = {}
    for edit in NoteEdit.objects.filter(group_id__in=group_ids).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_note.setdefault(edit.group_id, edit)
    chem_edits = {}
    for edit in ChemistryEdit.objects.filter(group_id__in=group_ids).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_edits.setdefault(edit.group_id, []).append(edit)

    for group_id, group_bags in by_group.items():
        group = group_bags[0].group
        chemical, _detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        rows.append({
            "group": group,
            "bags": group_bags,
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "note_edit": latest_note.get(group_id),
            # آخر تعديلين بس: الشاشة دي بتعرض المصنع كله، وتاريخ التعديلات
            # الكامل مكانه شيت الوردية.
            "trail_edits": chem_edits.get(group_id, [])[:2],
            "can_edit": allowed_for(group_bags[0].report),
            "can_edit_note": rotation.can_edit_chemical_note(request.user, group_bags[0].report),
        })

    # عناصر التحليل: نفس الأعمدة اللي في شاشة الوردية
    from dcp import items as item_tools

    chem_items = item_tools.chem_items()
    phys_items = item_tools.phys_items()
    sample_saved = item_tools.sample_values([b.group for b in page_bags if b.group_id])
    bag_saved = item_tools.bag_levels(page_bags)
    for bag in page_bags:
        saved_levels = bag_saved.get(bag.pk, {})
        bag.extra_cells = [(item, saved_levels.get(item.pk, "")) for item in phys_items]
    for row in rows:
        saved = sample_saved.get(row["group"].pk, {})
        row["extra_cells"] = [(item, saved.get(item.pk)) for item in chem_items]

    return render(request, "dcp/all_bags.html", {
        "rows": rows,
        "chem_items": chem_items,
        "phys_items": phys_items,
        "orphans": orphans,
        "page": page,
        "total_bags": totals["count"] or 0,
        "total_tons": trim_decimal(Decimal(totals["kg"] or 0) / Decimal("1000")),
        "can_edit_any": any(row["can_edit"] for row in rows) or any(bag.can_edit_row for bag in orphans),
    })



@login_required(login_url="dcp:login")
def all_bags_export(request):
    """تنزيل «كل البجزات» كملف إكسل — نفس صفوف الشيت ونفس أعمدةها."""
    content = all_bags_workbook()
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="dcp-all-bags-{timezone.localdate():%Y%m%d}.xlsx"'
    )
    return response



@login_required(login_url="dcp:login")
def all_bags_export_pdf(request):
    """تنزيل «كل البجزات» PDF — صفحة لكل وردية بنفس أعمدة الشيت."""
    reports = (
        DcpReport.objects.filter(bags__isnull=False)
        .distinct()
        .order_by("-date", "-shift_no")
    )
    content = pdf.bags_pdf(list(reports), title="كل البجزات")
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="dcp-all-bags-{timezone.localdate():%Y%m%d}.pdf"'
    )
    return response



@login_required(login_url="dcp:login")
def production_classify(request):
    """الخطوة التانية: تصنيف كل بجزة على حدة، وتحاليل عينتها قدامها."""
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
    can_edit_note = rotation.can_edit_chemical_note(request.user, report)
    window = rotation.window_text(request.user, report)

    from dcp.models import ChemistryEdit, NoteEdit
    latest_note = {}
    for edit in NoteEdit.objects.filter(
        group__report=report
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_note.setdefault(edit.group_id, edit)
    chem_edits = {}
    for edit in ChemistryEdit.objects.filter(
        group__report=report
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_edits.setdefault(edit.group_id, []).append(edit)

    bags, rows, orphans = _classify_rows(
        report, can_edit, can_edit_note,
        latest_note=latest_note, chem_edits=chem_edits,
    )

    def _page(posted=None):
        """الصفحة كاملة. لو الحفظ اترفض، الخانات ترجع باللي اتكتب فيها."""
        from dcp import items as item_tools

        return render(request, "dcp/production_classify.html", {
        "shift": current,
        "report_shift": {
            "group": report.shift_group,
            "slot_label": report.shift_label,
            "date": report.date,
        },
        "report": report,
        "bags": bags,
        "rows": rows,
        "orphans": orphans,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "properties": PROPERTIES,
        "chem_fields": production.CHEM_FIELDS,
        "chem_items": item_tools.chem_items(),
        "phys_items": item_tools.phys_items(),
        "can_edit_note": can_edit_note,
        "empty": not bags,
        "posted": posted,
        "saved_errors": posted is not None,
        })

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect(f"{reverse('dcp:production_classify')}?report={report.pk}")
        count, problems = production.save_classification(
            report, request.POST,
            allow_note=rotation.can_edit_chemical_note(request.user),
            user=request.user,
        )
        if problems:
            messages.error(request, _t("مفيش حاجة اتحفظت — ") + " · ".join(problems[:8]))
            return _page(request.POST)
        messages.success(request, _t("اتحفظ: اتصنّفت {a1} بجزة على الوردية {a2}.").format(a1=count, a2=report.code))
        return redirect(f"{reverse('dcp:production_classify')}?report={report.pk}")

    return _page()


def _classify_rows(report, can_edit, can_edit_note, latest_note=None, chem_edits=None):
    """صفوف جدول التصنيف: صف العينة الممثلة وفوقه بجزاتها.

    نفس الدالة بتستخدمها شاشة الإدخال وشاشة العرض في البيانات المسجلة، عشان
    الشكل والأرقام يبقوا واحد بالظبط.
    """
    latest_note = latest_note or {}
    chem_edits = chem_edits or {}
    bags = list(report.bags.select_related("group").order_by("number"))

    for bag in bags:
        # الارتفاع بيظهر بس لما التصنيف النهائي (التحليل + علامات IM/OVER/COLOR)
        # يطلع أصفر أو أخضر. أي لون تاني — R أو W أو B أو G+Y — الخانة «—».
        values = bag.values
        final_class = final_classification(
            values, height_for_pick(bag.height_pick),
            bag.im_mark, bag.over_mark, bag.color_mark,
        )
        bag.yg_branch = final_class in ("Y", "G")
        # «الأبيض» مقفول طول ما البجزة حمرا لأي سبب، إلا لو الأحمر جه من
        # علامة R في IM/OVER/COLOR والكيمياء سليمة.
        bag.white_locked = white_locked(
            values, None, bag.im_mark, bag.over_mark, bag.color_mark,
            bag.classification, bag.classification_override or "",
        )

    # عناصر التحليل المضافة: خلية لكل عنصر شغال، وقيمها المحفوظة.
    from dcp import items as item_tools

    chem_items = item_tools.chem_items()
    phys_items = item_tools.phys_items()
    sample_saved = item_tools.sample_values([b.group for b in bags if b.group_id])
    bag_saved = item_tools.bag_levels(bags)
    for bag in bags:
        saved_levels = bag_saved.get(bag.pk, {})
        bag.extra_cells = [(item, saved_levels.get(item.pk, "")) for item in phys_items]

    # صف العينة وفوقه بجزاتها: تحليل واحد للعينة، وكل بجزة صف لوحدها.
    rows = []
    orphans = []
    by_group = OrderedDict()
    for bag in bags:
        if bag.group_id is None:
            orphans.append(bag)
        else:
            by_group.setdefault(bag.group_id, []).append(bag)

    for group_id, group_bags in by_group.items():
        group = group_bags[0].group
        chemical, _detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        rows.append({
            "group": group,
            "bags": group_bags,
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "note_edit": latest_note.get(group_id),
            "trail_edits": chem_edits.get(group_id, []),
            "can_edit": can_edit,
            "can_edit_note": can_edit_note,
        })

    for bag in orphans:
        bag.can_edit_row = can_edit

    # خلايا العناصر الكيميائية على صف العينة: (العنصر، القيمة المحفوظة)
    for row in rows:
        saved = sample_saved.get(row["group"].pk, {})
        row["extra_cells"] = [(item, saved.get(item.pk)) for item in chem_items]

    return bags, rows, orphans

