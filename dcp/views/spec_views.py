"""spec_views: moved verbatim out of dcp/views.py."""

from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils.translation import gettext as _t
from django.shortcuts import redirect, render
from django.utils import timezone
from dcp.models import CNumberSettings, PackingSpec, PROPERTIES, PROPERTY_CODES, PROPERTY_LABELS, PROPERTY_UNITS, Bag, Cycle, Reason, SpecLimit, SpecSheet
from .common_views import _dec


@login_required(login_url="dcp:login")
def spec(request):
    """المواصفة: ورقة المواصفة فوق، وتحتها كارتين — البجزات، وتعبئة الشكاير."""
    can_edit = request.user.can("set.spec", "edit")

    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        if request.POST.get("action") == "sheet":
            upload = request.FILES.get("sheet")
            if upload is None:
                messages.error(request, _t("اختار صورة الأول."))
                return redirect("dcp:spec")
            if not (upload.content_type or "").startswith("image/"):
                messages.error(request, _t("الملف لازم يكون صورة."))
                return redirect("dcp:spec")
            SpecSheet.objects.create(
                image=upload.read(),
                content_type=upload.content_type or "image/png",
                uploaded_by=request.user,
            )
            messages.success(request, _t("صورة المواصفة اتحدّثت."))
            return redirect("dcp:spec")
        # أي تعديل حدود بيتبعت من صفحة البجزات
        return spec_bags(request)

    return render(request, "dcp/spec_hub.html", {
        "can_edit_spec": can_edit,
        "sheet": SpecSheet.latest(),
        "packing_spec": PackingSpec.current(),
    })



@login_required(login_url="dcp:login")
def spec_bags(request):
    """المواصفة: كل الأدوار تقراها، والأدمن والمدير ورئيس القسم بس هما اللي بيغيّروا فيها."""
    can_edit = request.user.can("set.spec", "edit")

    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)

        if request.POST.get("action") == "sheet":
            upload = request.FILES.get("sheet")
            if upload is None:
                messages.error(request, _t("اختار صورة الأول."))
                return redirect("dcp:spec_bags")
            if not (upload.content_type or "").startswith("image/"):
                messages.error(request, _t("الملف لازم يكون صورة."))
                return redirect("dcp:spec_bags")
            SpecSheet.objects.create(
                image=upload.read(),
                content_type=upload.content_type or "image/png",
                uploaded_by=request.user,
            )
            messages.success(request, _t("صورة المواصفة اتحدّثت."))
            return redirect("dcp:spec_bags")

        prop = (request.POST.get("property") or "").strip()
        effective_from = request.POST.get("effective_from") or ""
        min_value = _dec(request.POST.get("min_value"))
        max_value = _dec(request.POST.get("max_value"))

        missing = []
        if prop not in PROPERTY_CODES:
            missing.append("الخاصية")
        if not effective_from:
            missing.append("تاريخ السريان")
        if min_value is None and max_value is None:
            missing.append("حد أدنى أو حد أقصى")
        if min_value is not None and max_value is not None and min_value > max_value:
            missing.append("ترتيب الحدين (الأدنى أكبر من الأقصى)")
        if missing:
            messages.error(request, _t("ناقص: ") + "، ".join(missing))
            return redirect("dcp:spec_bags")

        _limit, created = SpecLimit.objects.update_or_create(
            property=prop,
            effective_from=effective_from,
            defaults={
                "min_value": min_value,
                "max_value": max_value,
                "note": (request.POST.get("note") or "").strip(),
                "created_by": request.user,
            },
        )
        messages.success(
            request,
            (_t("حد جديد اتسجل") if created else _t("حد بنفس تاريخ السريان اتحدّث"))
            + _t(" — {prop} من {frm}.").format(prop=PROPERTY_LABELS[prop], frm=effective_from),
        )
        return redirect("dcp:spec_bags")

    rows = []
    for code in PROPERTY_CODES:
        history = list(SpecLimit.objects.filter(property=code).order_by("-effective_from"))
        rows.append({
            "code": code,
            "label": PROPERTY_LABELS[code],
            "unit": PROPERTY_UNITS[code],
            "history": history,
            "current": SpecLimit.for_date(code, timezone.localdate()),
        })

    return render(request, "dcp/spec.html", {
        "rows": rows,
        "properties": PROPERTIES,
        "today": timezone.localdate(),
        "can_edit_spec": can_edit,
        "sheet": SpecSheet.latest(),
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

