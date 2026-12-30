"""شاشات مصنع حمض الفسفوريك (PA).

الشاشات مبنية على البروتوتايب اللي المستخدم بعته: عربيات/مكعبات/جراكن مقسومة
على تركيز 61.5% و43%، تحليل Ca% و SO4% و P2O5% و Density، قرار مطابق/غير
مطابق بصاحبه، وحالة بتقول الحاجة الناقصة بالاسم. الأرضية والتحميل بيعرضوا
المطابق المتاح بس، والتحميل بينقص من المتاح. عربيات لم يتم تحميلها بأسعار
الرفض، واستلام البجزات عرض فقط.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from pa import sections as pa_sections
from pa.models import PaCarSample, PaSample

POSITIONS = [PaCarSample.POS_START, PaCarSample.POS_MIDDLE, PaCarSample.POS_END]


def _crumbs(*extra):
    crumbs = [(_("الرئيسية"), "/"), (_("حمض الفسفوريك"), "/pa/")]
    crumbs.extend(extra)
    return crumbs


def _grade(raw):
    """تركيز من الرابط (61.5 أو 43) أو None."""
    if raw in (None, ""):
        return None
    if raw in pa_sections.GRADE_KEYS:
        return pa_sections.GRADE_KEYS[raw]
    if raw in ("61.5", "43"):
        return raw
    return None


def _num(raw):
    """رقم من الفورم، أو None لو فاضي/مش رقم."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return Decimal(raw)
    except (InvalidOperation, ValueError):
        return None


def _int(raw):
    raw = (raw or "").strip()
    if not raw.isdigit():
        return None
    return int(raw)


def _tabs(active):
    return [{"key": key, "name": name, "active": key == active} for key, name in pa_sections.TABS]


def _home_cards():
    """كروت الأقسام السبعة على الصفحة الرئيسية — زي كروت المصنع القديمة."""
    cards = []
    for key, name in pa_sections.TABS:
        if key in ("trucks", "cubes", "jerrycans"):
            url = reverse("pa:pa_section", kwargs={"section": key})
            hint = _("تركيز 61.5% و43% — إدخال التحليل والقرار.")
        elif key == "floor":
            url, hint = reverse("pa:pa_floor"), _("المطابق المتاح على الأرضية.")
        elif key == "loading":
            url, hint = reverse("pa:pa_loading"), _("تحميل من المطابق المتاح.")
        elif key == "unloaded":
            url, hint = reverse("pa:pa_unloaded"), _("العربيات المرفوضة وأسبابها.")
        else:
            url, hint = reverse("pa:pa_receive"), _("البجزات الجاية من DCP — عرض فقط.")
        cards.append({"key": key, "name": name, "url": url, "hint": hint})
    return cards


@login_required(login_url="dcp:login")
def home(request):
    """الصفحة الرئيسية للمصنع: كروت الأقسام السبعة."""
    return render(request, "pa/home.html", {
        "cards": _home_cards(),
        "tabs": _tabs(None),
        "nav_crumbs": [(_("الرئيسية"), "/"), (_("حمض الفسفوريك"), None)],
        "nav_up": "/",
    })


def _car_rows(rows):
    """صفوف العربيات مع عيناتها مرتبة للموضع."""
    out = []
    for record in rows:
        samples = list(record.samples.all())
        by_pos = {p: [s for s in samples if s.position == p] for p in POSITIONS}
        lines = []
        for pos in POSITIONS:
            group = by_pos[pos]
            for slot, sample in enumerate(group):
                lines.append({"pos": pos, "slot": slot, "sample": sample,
                              "label": PaCarSample.POS_CHOICES and dict(PaCarSample.POS_CHOICES)[pos],
                              "extra": slot > 0})
        if not lines:
            # عربية جديدة من غير عينات: لازم يظهر لها سطر فاضي عشان المستخدم يكتب فيه.
            lines = [{"pos": PaCarSample.POS_START, "slot": 0, "sample": None,
                      "label": dict(PaCarSample.POS_CHOICES)[PaCarSample.POS_START],
                      "extra": False}]
        out.append({"record": record, "lines": lines, "by_pos": by_pos})
    return out


def _rows_for(kind, grade):
    rows = PaSample.objects.filter(kind=kind, grade=grade)
    if kind == PaSample.KIND_CAR:
        rows = rows.prefetch_related("samples")
    return list(rows)


@login_required(login_url="dcp:login")
def section(request, section):
    """قسم: مربعين التركيز، أو جدول الإدخال لتركيز واحد."""
    if section == "receive-dcp":
        return receive(request)
    found = pa_sections.get(section)
    if found is None:
        raise Http404("القسم مش موجود.")
    kind = pa_sections.KIND_OF.get(section)
    grade = _grade(request.GET.get("grade"))
    ctx = {
        "section": found,
        "tabs": _tabs(section),
        "grades": pa_sections.GRADES if kind else (),
        "nav_crumbs": _crumbs((found["name_ar"], None)),
        "nav_up": "/pa/",
    }
    if kind is None:
        return render(request, "pa/section.html", ctx)
    if grade is None:
        ctx["grade_tiles"] = [
            {"label": label, "value": value,
             "count": PaSample.objects.filter(kind=kind, grade=value).count()}
            for label, value in (("61.5%", "61.5"), ("43%", "43"))
        ]
        return render(request, "pa/section.html", ctx)
    records = _rows_for(kind, grade)
    # سطر جديد مش بيتحفظ في قاعدة البيانات: بنعرض سطر فاضي (نسخة مش محفوظة) آخر
    # الجدول، وبيختفي لو المستخدم مشي من الصفحة. لو آخر سطر فاضي أصلًا مش بنزيد
    # واحد تاني.
    draft = None
    if not records or (records[-1].number or "").strip():
        draft = PaSample(kind=kind, grade=grade)
    ctx.update({
        "draft": draft,
        "grade": grade,
        "grade_label": "61.5%" if grade == "61.5" else "43%",
        "kind": kind,
        "cars": _car_rows(records) if kind == PaSample.KIND_CAR else None,
        "rows": records if kind != PaSample.KIND_CAR else None,
        "positions": [(p, dict(PaCarSample.POS_CHOICES)[p]) for p in POSITIONS],
        "max_slot": 2,
    })
    return render(request, "pa/grid.html", ctx)


@login_required(login_url="dcp:login")
def row_save(request):
    """حفظ سطر (عربية/مكعب/جركن) من فورم الإدخال."""
    if request.method != "POST":
        return redirect("pa:pa_home")
    back = request.POST.get("back") or reverse("pa:pa_home")
    kind = request.POST.get("kind")
    grade = _grade(request.POST.get("grade"))
    if kind not in pa_sections.KIND_OF.values() or grade is None:
        messages.error(request, _("السطر مش مظبوط."))
        return redirect(back)

    with transaction.atomic():
        record_id = _int(request.POST.get("id"))
        record = PaSample.objects.filter(pk=record_id).first() if record_id else None
        creating = record is None
        if creating:
            if not (request.POST.get("number") or "").strip():
                # سطر من غير رقم مش بيتحفظ خالص — مفيش صفوف فاضية في قاعدة البيانات.
                messages.error(request, _("اكتب رقم السطر الأول — مفيش سطر بيتحفظ من غير رقم."))
                return redirect(back)
            record = PaSample(kind=kind, grade=grade, created_by=request.user)
        record.number = (request.POST.get("number") or "").strip()[:40]
        record.not_analyzed = bool(request.POST.get("not_analyzed"))
        if kind == PaSample.KIND_CAR:
            record.qty = None
            record.unit_weight = _num(request.POST.get("unit_weight"))
            # لازم السجل يتحفظ الأول: الفلترة على عينات سجل مش محفوظ بترمي ValueError.
            record.save()
            for pos in POSITIONS:
                values = [_num(request.POST.get(f"s_{pos}_{slot}_{i}"))
                          for slot in range(3) for i in range(4)]
                for slot in range(3):
                    chunk = values[slot * 4:(slot + 1) * 4]
                    if all(v is None for v in chunk):
                        PaCarSample.objects.filter(record=record, position=pos, slot=slot).delete()
                        continue
                    sample, _created = PaCarSample.objects.get_or_create(
                        record=record, position=pos, slot=slot)
                    sample.ca, sample.so4, sample.p2o5, sample.density = chunk
                    sample.save()
        else:
            record.qty = _int(request.POST.get("qty"))
            record.unit_weight = _num(request.POST.get("unit_weight")) if kind == PaSample.KIND_JERRY else None
            record.ca = _num(request.POST.get("ca"))
            record.so4 = _num(request.POST.get("so4"))
            record.p2o5 = _num(request.POST.get("p2o5"))
            record.density = _num(request.POST.get("density"))
        decision = request.POST.get("decision") or ""
        record.decision = decision if decision in (PaSample.DECISION_OK, PaSample.DECISION_NO) else ""
        record.decided_by = (request.POST.get("decided_by") or "").strip()[:120]
        if record.decision or record.decided_by:
            record.decided_at = timezone.now()
        record.save()

    messages.success(request, _("اتحفظ السطر."))
    return redirect(back)


@login_required(login_url="dcp:login")
def extra(request):
    """إضافة/حذف عينة استثنائية على موضع في عربية."""
    if request.method != "POST":
        return redirect("pa:pa_home")
    back = request.POST.get("back") or reverse("pa:pa_home")
    record = PaSample.objects.filter(pk=_int(request.POST.get("id")), kind=PaSample.KIND_CAR).first()
    pos = request.POST.get("pos")
    if record is None or pos not in POSITIONS:
        messages.error(request, _("مش لاقي العربية."))
        return redirect(back)
    action = request.POST.get("action")
    with transaction.atomic():
        if action == "add":
            used = list(record.samples.filter(position=pos).values_list("slot", flat=True))
            free = next((slot for slot in range(1, 3) if slot not in used), None)
            if free is None:
                messages.error(request, _("الموضع ده فيه استثنائيتين خلاص."))
            else:
                PaCarSample.objects.create(record=record, position=pos, slot=free)
        elif action == "del":
            slot = _int(request.POST.get("slot")) or 0
            if slot:
                record.samples.filter(position=pos, slot=slot).delete()
    return redirect(back)


@login_required(login_url="dcp:login")
def commit(request):
    """حفظ: السطور اللي قرارها كامل بتتعلّم محفوظة، والباقي بيتعدّ."""
    if request.method != "POST":
        return redirect("pa:pa_home")
    back = request.POST.get("back") or reverse("pa:pa_home")
    kind = request.POST.get("kind")
    grade = _grade(request.POST.get("grade"))
    saved_count = left = 0
    for record in PaSample.objects.filter(kind=kind, grade=grade):
        if not record.number:
            continue
        if record.not_analyzed or (record.decision and not record.missing()):
            record.saved = True
            if record.not_analyzed:
                record.decided_at = timezone.now()
            if kind == PaSample.KIND_CAR and (record.not_analyzed or record.decision == PaSample.DECISION_NO):
                record.unit_weight = Decimal("0")
            record.save()
            saved_count += 1
        else:
            left += 1
    message = _("اتحفظ ") + str(saved_count)
    if left:
        message += _("، وفاضل ") + str(left) + _(" ناقص بياناته")
    messages.success(request, message)
    return redirect(back)


@login_required(login_url="dcp:login")
def history(request, section):
    """نتائج سابقة: المحفوظ بس لنفس القسم والتركيز."""
    found = pa_sections.get(section)
    kind = pa_sections.KIND_OF.get(section)
    grade = _grade(request.GET.get("grade"))
    if found is None or kind is None or grade is None:
        raise Http404("القسم مش موجود.")
    records = list(PaSample.objects.filter(kind=kind, grade=grade, saved=True)
                   .prefetch_related("samples"))
    lines = []
    for record in records:
        if kind != PaSample.KIND_CAR:
            lines.append({"record": record, "label": "", "values": record})
        else:
            for sample in record.samples.all():
                lines.append({"record": record, "label": sample, "values": record})
    return render(request, "pa/history.html", {
        "section": found,
        "grade": grade,
        "grade_label": "61.5%" if grade == "61.5" else "43%",
        "kind": kind,
        "lines": lines,
        "tabs": _tabs(section),
        "nav_crumbs": _crumbs((found["name_ar"], None), (_("نتائج سابقة"), None)),
        "nav_up": reverse("pa:pa_section", kwargs={"section": section}) + f"?grade={grade}",
    })


@login_required(login_url="dcp:login")
def floor(request):
    """الموجود على الأرضية: المطابق بس، المتاح لكل تركيز."""
    table = []
    for kind in (PaSample.KIND_CUBE, PaSample.KIND_JERRY):
        row = {"kind": kind, "name": dict(PaSample.KIND_CHOICES)[kind], "cells": []}
        for grade in pa_sections.GRADE_KEYS.values():
            total = 0
            for record in PaSample.objects.filter(kind=kind, grade=grade, saved=True,
                                                  not_analyzed=False, decision=PaSample.DECISION_OK):
                if not record.missing():
                    total += record.remaining
            row["cells"].append(total)
        table.append(row)
    return render(request, "pa/floor.html", {
        "grades": pa_sections.GRADES,
        "table": table,
        "tabs": _tabs("floor"),
        "nav_crumbs": _crumbs((_("الأرضية"), None)),
        "nav_up": "/pa/",
    })


@login_required(login_url="dcp:login")
def loading(request):
    """التحميل: العربيات المطابقة، إجمالي المحمّل، والمتاح للتحميل."""
    cars = [r for r in PaSample.objects.filter(kind=PaSample.KIND_CAR).order_by("grade", "number") if r.okay]
    loaded_totals = []
    for kind in (PaSample.KIND_CUBE, PaSample.KIND_JERRY):
        row = {"kind": kind, "name": dict(PaSample.KIND_CHOICES)[kind], "cells": []}
        for grade in pa_sections.GRADE_KEYS.values():
            total = sum(r.loaded_qty for r in PaSample.objects.filter(
                kind=kind, grade=grade, saved=True, not_analyzed=False,
                decision=PaSample.DECISION_OK) if not r.missing())
            row["cells"].append(total)
        loaded_totals.append(row)
    available = []
    for record in PaSample.objects.filter(kind__in=[PaSample.KIND_CUBE, PaSample.KIND_JERRY]).order_by("grade", "kind", "number"):
        if record.okay and record.remaining > 0:
            available.append(record)
    return render(request, "pa/loading.html", {
        "grades": pa_sections.GRADES,
        "cars": cars,
        "loaded_totals": loaded_totals,
        "available": available,
        "tabs": _tabs("loading"),
        "nav_crumbs": _crumbs((_("التحميل"), None)),
        "nav_up": "/pa/",
    })


@login_required(login_url="dcp:login")
def load(request):
    """تحميل كمية من عينة مطابقة: بتنقص من المتاح وبتقفل الصف."""
    if request.method != "POST":
        return redirect("pa:pa_loading")
    record = PaSample.objects.filter(pk=_int(request.POST.get("id"))).first()
    qty = _int(request.POST.get("qty"))
    if record is None or qty is None or not record.okay:
        messages.error(request, _("مش متاح للتحميل."))
        return redirect("pa:pa_loading")
    left = record.remaining
    if qty < 1 or qty > left:
        messages.error(request, _("الكمية لازم تكون من 1 إلى ") + str(left))
        return redirect("pa:pa_loading")
    record.loaded_qty = F("loaded_qty") + qty
    record.save(update_fields=["loaded_qty"])
    messages.success(request, _("اتحمّل ") + str(qty) + _(" من ") + record.number)
    return redirect("pa:pa_loading")


@login_required(login_url="dcp:login")
def unloaded(request):
    """عربيات لم يتم تحميلها: المرفوضة بسببها."""
    rows = []
    for record in PaSample.objects.filter(kind=PaSample.KIND_CAR, saved=True).order_by("grade", "number"):
        if record.not_analyzed or record.decision == PaSample.DECISION_NO:
            rows.append({
                "record": record,
                "reason": _("غير مطابق ولم يتم التحليل") if record.not_analyzed else _("غير مطابق بعد التحليل"),
            })
    return render(request, "pa/unloaded.html", {
        "rows": rows,
        "tabs": _tabs("unloaded"),
        "nav_crumbs": _crumbs((_("عربيات لم يتم تحميلها"), None)),
        "nav_up": "/pa/",
    })


@login_required(login_url="dcp:login")
def receive(request):
    """استلام البجزات من DCP — قراءة فقط من حركات DCP نفسها.

    المصدر الحقيقي في DCP حركتين، وبنعرضهم كل واحد لوحده من غير جمع:
    «صرف البجزات لمصنع حمض الفسفوريك» (ChurchAcidIssue) بمصادره الأربعة،
    و«تسليم البجزات الصناعى للمخزن» (ChurchIndustrialIssue) اللي بيغذّي رصيد
    الصناعى اللي منه بيتصرف لحمض الفسفوريك. مفيش أي كتابة في جداول DCP.
    """
    from dcp.models.church import ChurchAcidIssue, ChurchIndustrialIssue

    issues = list(ChurchAcidIssue.objects.order_by("-date", "-created_at", "-pk"))
    source_rows = []
    seen = {}
    for issue in issues:
        label = issue.source_label
        bucket = seen.setdefault(label, {"label": label, "quantity": 0, "count": 0, "last": issue.date})
        bucket["quantity"] += issue.quantity
        bucket["count"] += 1
    source_rows = sorted(seen.values(), key=lambda row: row["label"])
    deliveries = list(ChurchIndustrialIssue.objects.order_by("-date", "-created_at", "-pk"))
    return render(request, "pa/receive.html", {
        "issues": issues,
        "source_rows": source_rows,
        "issues_total": sum(issue.quantity for issue in issues),
        "deliveries": deliveries,
        "deliveries_total": sum(row.quantity for row in deliveries),
        "tabs": _tabs("receive-dcp"),
        "nav_crumbs": _crumbs((_("استلام البجزات"), None)),
        "nav_up": "/pa/",
    })
