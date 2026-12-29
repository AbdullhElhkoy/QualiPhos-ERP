"""spec_views: moved verbatim out of dcp/views.py."""

import re

from datetime import date
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils.translation import gettext as _t
from django.shortcuts import redirect, render
from django.utils import timezone
from dcp.class_rules import OP_LABELS, OPS, RESULTS, current
from dcp.models import AnalysisItem, ClassRules, CNumberSettings, PackingSpec, PROPERTIES, PROPERTY_CODES, PROPERTY_LABELS, PROPERTY_UNITS, Bag, Cycle, Reason, SpecLimit, SpecSheet
from .common_views import _dec


@login_required(login_url="dcp:login")
def spec(request):
    """المواصفة: كارت البجزات، وكارت تعبئة الشكاير."""
    if request.method == "POST":
        return spec_bags(request)
    return render(request, "dcp/spec_hub.html", {"packing_spec": PackingSpec.current()})


def _effective_date(raw):
    """تاريخ السريان من الفورم (YYYY-MM-DD)، والافتراضي النهارده."""
    raw = (raw or "").strip()
    if not raw:
        return timezone.localdate()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _plain(value):
    """الرقم زي ما بيتكتب في الخانة: بالنقطة، من غير أصفار زيادة ولا فواصل عربية."""
    if value is None or value == "":
        return ""
    number = Decimal(str(value)).normalize()
    if number == number.to_integral_value():
        return str(number.quantize(Decimal(1)))
    return format(number, "f")


def _limit_value(raw):
    """(الخانة اتكتب فيها؟، القيمة). الفاضي = مفيش حد، والمش رقم = رفض من غير مسح."""
    raw = (raw or "").strip()
    if not raw:
        return True, None
    try:
        value = Decimal(raw.replace("٫", "."))
    except (InvalidOperation, ArithmeticError):
        return False, None
    if not value.is_finite():
        return False, None
    return True, value


def _save_limits(request):
    """حدود شاشة التحليل: الخانة اللي اتغيرت بس بتتسجل بتاريخ النهارده.

    الخانة اللي فيها كلام مش رقم بتترفض والشاشة بتقول — القيمة القديمة ما تتسمحش.
    """
    today = timezone.localdate()
    saved_any = False
    for code, label, _unit in PROPERTIES:
        got = [_limit_value(request.POST.get(f"{side}_{code}")) for side in ("min", "max")]
        if not all(ok for ok, _v in got):
            messages.error(
                request,
                _t("ما اتحفظش — {label}: اكتب الأرقام بالنقطة، زي 3.5.").format(label=label))
            continue
        low, high = (value for _ok, value in got)
        if low is not None and high is not None and low > high:
            messages.error(request, _t("ما اتحفظش — {label}: الأدنى أكبر من الأقصى.").format(label=label))
            continue
        old = SpecLimit.for_date(code, today)
        if (low, high) == ((old.min_value, old.max_value) if old else (None, None)):
            continue
        SpecLimit.objects.update_or_create(
            property=code, effective_from=today,
            defaults={"min_value": low, "max_value": high, "created_by": request.user})
        saved_any = True
    if saved_any:
        messages.success(request, _t("الحدود اتحفظت."))


@login_required(login_url="dcp:login")
def spec_bags(request):
    """جدول قواعد التصنيف: اللي متعدّل هنا هو اللي بيحكم."""
    can_edit = request.user.can("set.spec", "edit")
    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        post = request.POST
        if post.get("action") == "limits":
            _save_limits(request)
            return redirect("dcp:spec_bags")
        rows, problems = [], []
        for prop, op, number, result in zip(*(post.getlist(n) for n in ("prop", "op", "number", "result"))):
            if not number.strip():
                continue  # صف فاضي = ممسوح
            value = _dec(number)
            if value is None or not value.is_finite() or prop not in PROPERTY_CODES \
                    or op not in OPS or result not in dict(RESULTS):
                problems.append(f"{prop} {number}")
                continue
            rows.append([prop, op, str(value), result])
        height = _dec(post.get("height_limit"))
        if height is None or not height.is_finite() or not 0 < height < 1000:
            problems.append("حد الارتفاع")
        day = _effective_date(post.get("effective_from"))
        if day is None:
            problems.append("تاريخ السريان")
        if problems or not rows:
            messages.error(request, _t("ما اتحفظش — ") + "، ".join(problems))
        else:
            # نسخة لكل تاريخ سريان: البجزة بتتحاكم على نسخة تاريخ إنتاجها.
            ClassRules.objects.update_or_create(
                effective_from=day,
                defaults={
                    "rows": rows, "height_limit": height,
                    "ca_f_is_red": "ca_f" in post, "created_by": request.user,
                },
            )
            messages.success(
                request,
                _t("المواصفة اتحفظت — سارية من {day}.").format(day=day.strftime("%d/%m/%Y")),
            )
        return redirect("dcp:spec_bags")

    rows, height, ca_f = current()
    today = timezone.localdate()
    limits = []
    for code, label, _unit in PROPERTIES:
        limit = SpecLimit.for_date(code, today)
        limits.append((code, label,
                       _plain(limit.min_value if limit else None),
                       _plain(limit.max_value if limit else None)))
    return render(request, "dcp/spec.html", {
        "rows": rows + ([["", ">", "", "R"]] * 3 if can_edit else []),
        "height_limit": _plain(height), "ca_f": ca_f, "can_edit_spec": can_edit,
        "properties": PROPERTIES, "ops": OP_LABELS.items(), "results": RESULTS,
        "limits": limits,
        "history": ClassRules.objects.select_related("created_by").order_by("-effective_from", "-pk")[:10],
        "today": timezone.localdate(),
    })


@login_required(login_url="dcp:login")
def spec_sheet(request):
    """صورة المواصفة المرفوعة (لو فيه)."""
    sheet = SpecSheet.latest()
    if sheet is None:
        return redirect("/static/branding/spec/class-rules.png")
    response = HttpResponse(bytes(sheet.image), content_type=sheet.content_type or "image/png")
    response["Cache-Control"] = "no-cache"
    return response



@login_required(login_url="dcp:login")
def limits(request):
    """الرابط القديم — بيودي على صفحة المواصفة."""
    return redirect("dcp:spec")



@login_required(login_url="dcp:login")
def reasons(request):
    if request.method == "POST":
        if not request.user.can("set.reasons", "edit"):
            messages.error(request, _t("قايمة الأسباب بيحدّثها رئيس القسم."))
            return redirect("dcp:reasons")
        kind = (request.POST.get("kind") or "").strip()
        code = (request.POST.get("code") or "").strip()
        label = (request.POST.get("label") or "").strip()
        if kind not in (Reason.KIND_R, Reason.KIND_W, Reason.KIND_PHYS):
            messages.error(request, _t("ناقص: النوع"))
        elif not code:
            messages.error(request, _t("ناقص: الكود"))
        else:
            _obj, created = Reason.objects.update_or_create(
                kind=kind, code=code, defaults={"label": label, "is_active": True}
            )
            messages.success(request, _t("السبب اتسجل.") if created else _t("السبب اتحدّث."))
        return redirect("dcp:reasons")

    return render(request, "dcp/reasons.html", {
        "groups": [
            (_t("أسباب الأحمر (R-C)"), Reason.objects.filter(kind=Reason.KIND_R).order_by("code")),
            (_t("أسباب الأبيض (W-C)"), Reason.objects.filter(kind=Reason.KIND_W).order_by("code")),
            (_t("أسباب فيزيائية"), Reason.objects.filter(kind=Reason.KIND_PHYS).order_by("code")),
        ],
        "kind_choices": Reason.KIND_CHOICES,
        "can_manage": request.user.can("set.reasons", "edit"),
    })



@login_required(login_url="dcp:login")
def cnumber_settings(request):
    """إعداد ترقيم رقم C: رقم البداية، الرقم الحالي، وكل كام طن يزيد."""
    counter = CNumberSettings.load()
    if request.method == "POST":
        if not request.user.can("set.cnumber", "edit"):
            messages.error(request, _t("إعداد الترقيم بيظبطه رئيس القسم."))
            return redirect("dcp:cnumber_settings")
        try:
            start_number = int((request.POST.get("start_number") or "").strip())
            current_number = int((request.POST.get("current_number") or "").strip())
            tons_per_step = int((request.POST.get("tons_per_step") or "").strip())
            tons_counted = Decimal((request.POST.get("tons_counted") or "0").strip() or "0")
        except (ValueError, ArithmeticError):
            messages.error(request, _t("الأرقام لازم تكون أرقام صحيحة."))
            return redirect("dcp:cnumber_settings")
        if min(start_number, current_number, tons_per_step) < 1:
            messages.error(request, _t("مفيش أرقام أقل من 1."))
            return redirect("dcp:cnumber_settings")
        if current_number < start_number:
            messages.error(request, _t("الرقم الحالي مش أقل من رقم البداية."))
            return redirect("dcp:cnumber_settings")
        if tons_counted < 0:
            messages.error(request, _t("الطن المتراكم مش أقل من صفر."))
            return redirect("dcp:cnumber_settings")
        counter.start_number = start_number
        counter.current_number = current_number
        counter.tons_per_step = tons_per_step
        counter.tons_counted = tons_counted
        counter.save()
        Cycle.get_or_create_number(current_number)
        messages.success(request, _t("الترقيم اتظبط على {a1}.").format(a1=counter.code))
        return redirect("dcp:cnumber_settings")

    total_tons = Bag.objects.aggregate(total=Sum("weight_kg"))["total"] or 0
    remaining = float(counter.tons_per_step) - float(counter.tons_counted or 0)
    # أول رقم بجزة في الخطوة الحالية = الطن المتراكم + 1، ولو الخطوة خلصت يبدأ من 1.
    next_bag = int(counter.tons_counted or 0) + 1
    if next_bag > int(counter.tons_per_step or 10000):
        next_bag = 1
    return render(request, "dcp/cnumber.html", {
        "counter": counter,
        "next_bag": next_bag,
        "remaining": f"{remaining:g}",
        "counted": f"{float(counter.tons_counted or 0):g}",
        "total_tons": f"{float(total_tons) / 1000.0:g}",
        "can_manage": request.user.can("set.cnumber", "edit"),
        "by_number": (
            Bag.objects.values("c_number")
            .annotate(total=Count("id"))
            .order_by("-c_number")[:10]
        ),
    })

@login_required(login_url="dcp:login")
def analysis_items(request):
    """عناصر التحليل: كل عنصر هنا بيبقى عمود في شاشة التصنيف.

    الكود ثابت بعد الإنشاء، ومفيش مسح: «شغال = لا» بيخفي العمود بس.
    """
    can_edit = request.user.can("set.items", "edit")
    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        post = request.POST
        if post.get("action") == "toggle":
            item = AnalysisItem.objects.filter(pk=post.get("item") or 0).first()
            if item is not None:
                item.is_active = not item.is_active
                item.save(update_fields=["is_active"])
                messages.success(
                    request,
                    _t("العنصر اتوقف.") if not item.is_active else _t("العنصر رجع شغال."))
            return redirect("dcp:analysis_items")

        code = (post.get("code") or "").strip().upper()
        label = (post.get("label") or "").strip()
        unit = (post.get("unit") or "").strip()
        kind = (post.get("kind") or "").strip()
        raw_position = (post.get("position") or "").strip()
        problems = []
        if not re.fullmatch(r"[A-Z0-9]{1,20}", code):
            problems.append(_t("الكود بحروف إنجليزي وأرقام بس"))
        elif code in PROPERTY_CODES:
            problems.append(_t("الكود ده للعناصر الأصلية"))
        elif AnalysisItem.objects.filter(code=code).exists():
            problems.append(_t("الكود مستخدم قبل كده"))
        if not label:
            problems.append(_t("الاسم"))
        if kind not in dict(AnalysisItem.KIND_CHOICES):
            problems.append(_t("النوع"))
        try:
            position = int(raw_position) if raw_position else (
                (AnalysisItem.objects.order_by("-position").values_list("position", flat=True).first() or 0) + 1)
        except ValueError:
            position = 0
            problems.append(_t("الترتيب"))
        if problems:
            messages.error(request, _t("ما اتضافش — ") + "، ".join(problems))
        else:
            AnalysisItem.objects.create(
                kind=kind, code=code, label=label, unit=unit, position=position)
            messages.success(request, _t("العنصر اتضاف."))
        return redirect("dcp:analysis_items")

    return render(request, "dcp/analysis_items.html", {
        "items": AnalysisItem.objects.all(),
        "can_edit": can_edit,
        "kinds": AnalysisItem.KIND_CHOICES,
        "reserved": PROPERTY_CODES,
    })

