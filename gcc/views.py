"""GCC screens. Batch 1: plant choice, home, shift, production entry."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t

from gcc import models, shifts


def _plant_or_404(request):
    plant = getattr(request, "gcc_plant", None)
    if plant is None:
        raise models.PlantNotSet("مفيش مصنع في الرابط.")
    return plant


def _base(request, plant):
    return {
        "plant": plant,
        "plants": models.Plant.objects.filter(is_active=True),
        "shift": shifts.current_shift(),
    }


@login_required(login_url="dcp:login")
def choose(request):
    """The GCC door: pick a plant once, then it is remembered."""
    plants = list(models.Plant.objects.filter(is_active=True))
    remembered = request.session.get("gcc_plant")
    if remembered and request.GET.get("ask") != "1":
        target = next((p for p in plants if p.code == remembered), None)
        if target is not None:
            return redirect("gcc:home", plant_code=target.code)
    if len(plants) == 1 and request.GET.get("ask") != "1":
        request.session["gcc_plant"] = plants[0].code
        return redirect("gcc:home", plant_code=plants[0].code)
    return render(request, "gcc/choose.html", {"plants": plants, "remembered": remembered})


@login_required(login_url="dcp:login")
def home(request, plant_code):
    plant = _plant_or_404(request)
    request.session["gcc_plant"] = plant.code
    ctx = _base(request, plant)
    ctx["reports"] = list(models.ShiftReport.objects.all()[:6])
    ctx["bags_count"] = models.Bag.objects.count()
    ctx["tons"] = sum((bag.tons for bag in models.Bag.objects.all()), Decimal("0"))
    return render(request, "gcc/home.html", ctx)


@login_required(login_url="dcp:login")
def shift(request, plant_code):
    """The plant's shift record for the shift the clock is in."""
    plant = _plant_or_404(request)
    date, slot, group = shifts.report_key()
    report = models.ShiftReport.objects.filter(date=date, shift_no=slot, shift_group=group).first()
    if request.method == "POST":
        if report is None:
            report = models.ShiftReport.objects.create(
                date=date, shift_no=slot, shift_group=group, created_by=request.user,
            )
            messages.success(request, _t("اتفتح سجل وردية {code} لتاريخ {date}.").format(
                code=report.code, date=date))
        return redirect("gcc:production", plant_code=plant.code)
    ctx = _base(request, plant)
    ctx["report"] = report
    ctx["today"] = date
    ctx["recent"] = list(models.ShiftReport.objects.all()[:10])
    return render(request, "gcc/shift.html", ctx)


def _decimal(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None


@login_required(login_url="dcp:login")
def production(request, plant_code):
    """Production entry: sample chemistry plus the bags of the current shift."""
    plant = _plant_or_404(request)
    date, slot, group = shifts.report_key()
    report = models.ShiftReport.objects.filter(date=date, shift_no=slot, shift_group=group).first()

    if request.method == "POST":
        if report is None:
            messages.error(request, _t("افتح سجل الوردية الأول."))
            return redirect("gcc:shift", plant_code=plant.code)
        allowed, why = shifts.can_edit(request.user, report)
        if not allowed:
            messages.error(request, why)
            return redirect("gcc:production", plant_code=plant.code)
        problems = []
        code = (request.POST.get("sample_code") or "").strip()
        numbers = request.POST.getlist("row_number")
        weights = request.POST.getlist("row_weight")
        batches = request.POST.getlist("row_batch")
        rows = []
        for index, number in enumerate(numbers):
            number = (number or "").strip()
            if not number:
                continue
            if not number.isdigit():
                problems.append(_t("الصف {row}: رقم البجزة لازم يكون رقم.").format(row=index + 1))
                continue
            weight = _decimal(weights[index] if index < len(weights) else "")
            rows.append({
                "number": int(number),
                "weight": weight if weight is not None else Decimal("1000"),
                "batch": (batches[index] if index < len(batches) else "").strip(),
            })
        if not rows and not code:
            problems.append(_t("اكتب رقم بجزة واحد على الأقل."))
        if not problems:
            counter = models.Sequence.load(models.Sequence.KIND_C_NUMBER)
            created = 0
            with transaction.atomic():
                sample = None
                if code:
                    sample = models.SampleGroup.objects.create(
                        report=report, code=code,
                        silo=(request.POST.get("sample_silo") or "").strip()[:1],
                        mc=_decimal(request.POST.get("mc")),
                        p2o5=_decimal(request.POST.get("p2o5")),
                        f_ppm=_decimal(request.POST.get("f_ppm")),
                        cl=_decimal(request.POST.get("cl")),
                        bd=_decimal(request.POST.get("bd")),
                        ca=_decimal(request.POST.get("ca")),
                        note=(request.POST.get("sample_note") or "").strip()[:200],
                        created_by=request.user,
                    )
                for row in rows:
                    if models.Bag.objects.filter(number=row["number"]).exists():
                        problems.append(_t("رقم البجزة {n} مسجل قبل كده في المصنع ده.").format(n=row["number"]))
                        continue
                    models.Bag.objects.create(
                        report=report, group=sample, number=row["number"],
                        c_number=counter.current, weight_kg=row["weight"],
                        batch_no=row["batch"], created_by=request.user,
                    )
                    created += 1
                if created:
                    counter.add_tons(sum((row["weight"] for row in rows), Decimal("0")) / Decimal("1000"))
            if created:
                messages.success(request, _t("اتحفظ {n} بجزة على وردية {code}.").format(
                    n=created, code=report.code))
            for problem in problems:
                messages.error(request, problem)
            return redirect("gcc:production", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["report"] = report
    ctx["bags"] = list(models.Bag.objects.all()[:60]) if report else []
    ctx["groups"] = list(models.SampleGroup.objects.all()[:20]) if report else []
    ctx["blank_rows"] = range(6)
    ctx["today"] = date
    return render(request, "gcc/production.html", ctx)
