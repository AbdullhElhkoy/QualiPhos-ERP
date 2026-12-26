"""GCC screens. Batch 1: plant choice, home, shift, production entry."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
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
    plants = list(models.Plant.objects.all())
    remembered = request.session.get("gcc_plant")
    if remembered and request.GET.get("ask") != "1":
        target = next((p for p in plants if p.code == remembered), None)
        if target is not None:
            return redirect("gcc:home", plant_code=target.code)
    active = [plant for plant in plants if plant.is_active and not plant.is_dcp]
    if len(active) == 1 and request.GET.get("ask") != "1":
        request.session["gcc_plant"] = active[0].code
        return redirect("gcc:home", plant_code=active[0].code)
    return render(request, "gcc/choose.html", {
        "plants": plants, "remembered": remembered, "active_count": len(active),
        "variant": "2" if request.GET.get("v") == "2" else "1",
    })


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


def _bags_by_numbers(raw):
    """The bag numbers typed in a form, as Bag rows of the current plant."""
    numbers = [item.strip() for item in (raw or "").replace(",", " ").split() if item.strip()]
    found, missing = [], []
    for number in numbers:
        if not number.isdigit():
            missing.append(number)
            continue
        bag = models.Bag.objects.filter(number=int(number)).first()
        if bag is None:
            missing.append(number)
        else:
            found.append(bag)
    return found, missing


def _current_report():
    date, slot, group = shifts.report_key()
    return models.ShiftReport.objects.filter(date=date, shift_no=slot, shift_group=group).first()


@login_required(login_url="dcp:login")
def delivery(request, plant_code):
    """Delivery to the plant store: the step that puts a ton inside the warehouse."""
    plant = _plant_or_404(request)
    if request.method == "POST":
        bags, missing = _bags_by_numbers(request.POST.get("bags"))
        problems = []
        if missing:
            problems.append(_t("أرقام مش موجودة في المصنع ده: {items}.").format(items=", ".join(missing)))
        already = [bag.number for bag in bags
                   if bag.delivery_lines.filter(delivery__destination=models.Delivery.DESTINATION_STORE).exists()]
        if already:
            problems.append(_t("بجزات متسلّمة قبل كده: {items}.").format(items=", ".join(map(str, already))))
        fresh = [bag for bag in bags if bag.number not in already]
        if not fresh and not problems:
            problems.append(_t("اكتب رقم بجزة واحد على الأقل."))
        if fresh:
            with transaction.atomic():
                record = models.Delivery.objects.create(report=_current_report(), created_by=request.user)
                for bag in fresh:
                    models.DeliveryLine.objects.create(delivery=record, bag=bag)
            messages.success(request, _t("اتسجل تسليم {n} بجزة للمخزن.").format(n=len(fresh)))
            return redirect("gcc:delivery", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["deliveries"] = list(models.Delivery.objects.all()[:20])
    ctx["lines"] = list(models.DeliveryLine.objects.all()[:40])
    return render(request, "gcc/delivery.html", ctx)


@login_required(login_url="dcp:login")
def packing(request, plant_code):
    """Packing: open a delivered ton into sacks."""
    plant = _plant_or_404(request)
    if request.method == "POST":
        bag = models.Bag.objects.filter(number=int(request.POST.get("bag") or 0)).first() if (
            request.POST.get("bag") or "").isdigit() else None
        sacks = request.POST.get("sacks") or ""
        problems = []
        if bag is None:
            problems.append(_t("رقم البجزة مش موجود في المصنع ده."))
        elif not sacks.isdigit() or int(sacks) <= 0:
            problems.append(_t("عدد الشكاير لازم يكون رقم أكبر من صفر."))
        elif not bag.delivery_lines.filter(delivery__destination=models.Delivery.DESTINATION_STORE).exists():
            problems.append(_t("الطن لازم يكون متسلّم للمخزن الأول."))
        elif models.SackGroup.objects.filter(source_bag=bag).exists():
            problems.append(_t("الطن ده متعبّى شكاير قبل كده."))
        if not problems:
            models.SackGroup.objects.create(
                source_bag=bag, sacks_count=int(sacks),
                weight_per_sack_kg=_decimal(request.POST.get("sack_kg")) or 25,
                batch_no=(request.POST.get("batch") or "").strip()[:40],
                created_by=request.user,
            )
            messages.success(request, _t("اتعبّى الطن {n} شكاير.").format(n=bag.number))
            return redirect("gcc:packing", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["groups"] = list(models.SackGroup.objects.all()[:30])
    return render(request, "gcc/packing.html", ctx)


@login_required(login_url="dcp:login")
def preparation(request, plant_code):
    """Preparation: a delivered ton marked ready, per section."""
    plant = _plant_or_404(request)
    if request.method == "POST":
        raw = (request.POST.get("bag") or "").strip()
        bag = models.Bag.objects.filter(number=int(raw)).first() if raw.isdigit() else None
        section = request.POST.get("section") or models.Preparation.SECTION_BAGS_EXPORT
        problems = []
        if bag is None:
            problems.append(_t("رقم البجزة مش موجود في المصنع ده."))
        elif section not in dict(models.Preparation.SECTION_CHOICES):
            problems.append(_t("القسم مش معروف."))
        elif not bag.delivery_lines.filter(delivery__destination=models.Delivery.DESTINATION_STORE).exists():
            problems.append(_t("الطن لازم يكون متسلّم للمخزن الأول."))
        elif models.Preparation.objects.filter(bag=bag).exists():
            problems.append(_t("الطن ده متجهّز قبل كده."))
        elif models.LoadingLine.objects.filter(bag=bag).exists():
            problems.append(_t("الطن اتحمّل — ما ينفعش يترجع للتجهيز."))
        if not problems:
            sacks = request.POST.get("sacks") or "0"
            models.Preparation.objects.create(
                bag=bag, section=section,
                sacks_count=int(sacks) if sacks.isdigit() else 0,
                created_by=request.user,
            )
            messages.success(request, _t("اتجهّز الطن {n}.").format(n=bag.number))
            return redirect("gcc:preparation", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["rows"] = list(models.Preparation.objects.all()[:30])
    ctx["sections"] = models.Preparation.SECTION_CHOICES
    return render(request, "gcc/preparation.html", ctx)


@login_required(login_url="dcp:login")
def loading(request, plant_code):
    """Loading: only delivered, prepared tons leave the store.

    Every bag row is locked (ordered by number, so two loadings cannot deadlock)
    and all the checks run inside that lock: a return that runs at the same
    moment waits, then finds the bag already loaded and refuses.
    """
    plant = _plant_or_404(request)
    if request.method == "POST":
        numbers = sorted({int(item) for item in
                          (request.POST.get("bags") or "").replace(",", " ").split()
                          if item.isdigit()})
        problems = []
        if not numbers:
            problems.append(_t("اكتب رقم بجزة واحد على الأقل."))
        else:
            with transaction.atomic():
                bags = list(models.Bag.objects.select_for_update()
                            .filter(number__in=numbers).order_by("number"))
                found = {bag.number for bag in bags}
                missing = [number for number in numbers if number not in found]
                if missing:
                    problems.append(_t("أرقام مش موجودة في المصنع ده: {items}.").format(
                        items=", ".join(map(str, missing))))
                not_delivered = [bag.number for bag in bags
                                 if not bag.delivery_lines.filter(
                                     delivery__destination=models.Delivery.DESTINATION_STORE).exists()]
                if not_delivered:
                    problems.append(_t("بجزات مش متسلّمة للمخزن: {items}.").format(
                        items=", ".join(map(str, not_delivered))))
                not_prepared = [bag.number for bag in bags
                                if not models.Preparation.objects.filter(bag=bag).exists()]
                if not_prepared:
                    problems.append(_t("بجزات مش متجهّزة: {items}.").format(
                        items=", ".join(map(str, not_prepared))))
                loaded = [bag.number for bag in bags
                          if models.LoadingLine.objects.filter(bag=bag).exists()]
                if loaded:
                    problems.append(_t("بجزات متحمّلة قبل كده: {items}.").format(
                        items=", ".join(map(str, loaded))))
                ready = [bag for bag in bags
                         if bag.number not in not_delivered and bag.number not in not_prepared
                         and bag.number not in loaded]
                if ready and not problems:
                    record = models.Loading.objects.create(
                        report=_current_report(),
                        customer_name=(request.POST.get("customer") or "").strip()[:120],
                        loading_type=request.POST.get("loading_type") or models.Loading.LOADING_EXPORT,
                        created_by=request.user,
                    )
                    for bag in ready:
                        models.LoadingLine.objects.create(loading=record, bag=bag)
                    messages.success(request, _t("اتحمّل {n} بجزة.").format(n=len(ready)))
                    return redirect("gcc:loading", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["loadings"] = list(models.Loading.objects.all()[:20])
    # سطور تحميل من غير سطر تسليم: خطأ بيانات بيظهر، مش بيتخفي.
    ctx["data_errors"] = [
        line for line in models.LoadingLine.objects.all()
        if not line.bag.delivery_lines.filter(delivery__destination=models.Delivery.DESTINATION_STORE).exists()
    ]
    return render(request, "gcc/loading.html", ctx)


@login_required(login_url="dcp:login")
def returns_store(request, plant_code):
    """A ton back from the store: the delivery line goes, the balance drops.

    The bag row is locked for the whole check-and-write, so a loading that is
    happening at the same moment either finishes first or waits for this one —
    the two can no longer both pass.
    """
    plant = _plant_or_404(request)
    if request.method == "POST":
        raw = (request.POST.get("bag") or "").strip()
        problems = []
        if not raw.isdigit():
            problems.append(_t("اكتب رقم بجزة صحيح."))
        else:
            with transaction.atomic():
                bag = models.Bag.objects.select_for_update().filter(number=int(raw)).first()
                if bag is None:
                    problems.append(_t("رقم البجزة مش موجود في المصنع ده."))
                else:
                    line = bag.delivery_lines.filter(
                        delivery__destination=models.Delivery.DESTINATION_STORE).first()
                    if line is None:
                        problems.append(_t("البجزة دي مش في المخزن."))
                    elif models.LoadingLine.objects.filter(bag=bag).exists():
                        problems.append(_t("الطن اتحمّل — ما ينفعش يترجع."))
                    elif models.WarehouseReturn.objects.filter(bag=bag).exists():
                        problems.append(_t("الطن ده اترجع قبل كده."))
                    else:
                        delivery = line.delivery
                        line.delete()
                        if not delivery.lines.exists():
                            delivery.delete()
                        models.WarehouseReturn.objects.create(
                            bag=bag, note=(request.POST.get("note") or "").strip()[:200],
                            created_by=request.user,
                        )
                        messages.success(request, _t("اترجّع الطن {n} من المخزن.").format(n=bag.number))
                        return redirect("gcc:returns_store", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["rows"] = list(models.WarehouseReturn.objects.all()[:30])
    return render(request, "gcc/returns_store.html", ctx)


@login_required(login_url="dcp:login")
def returns_customer(request, plant_code):
    """Product a customer sent back, recorded as a quantity."""
    plant = _plant_or_404(request)
    if request.method == "POST":
        customer = (request.POST.get("customer") or "").strip()
        tons = _decimal(request.POST.get("tons"))
        problems = []
        if not customer:
            problems.append(_t("اسم العميل مطلوب."))
        if tons is None or tons <= 0:
            problems.append(_t("الطنانة لازم تكون رقم أكبر من صفر."))
        if not problems:
            models.CustomerReturn.objects.create(
                customer_name=customer[:120], tons=tons,
                note=(request.POST.get("note") or "").strip()[:200],
                created_by=request.user,
            )
            messages.success(request, _t("اتسجل مرتجع عميل {name}.").format(name=customer))
            return redirect("gcc:returns_customer", plant_code=plant.code)
        for problem in problems:
            messages.error(request, problem)

    ctx = _base(request, plant)
    ctx["rows"] = list(models.CustomerReturn.objects.all()[:30])
    return render(request, "gcc/returns_customer.html", ctx)


@login_required(login_url="dcp:login")
def reports(request, plant_code):
    """Production, store and loading totals per shift."""
    plant = _plant_or_404(request)
    rows = []
    for report in models.ShiftReport.objects.all()[:20]:
        bags = report.bags.count()
        tons = report.tons
        delivered = sum(
            (line.bag.tons for line in models.DeliveryLine.objects.filter(
                bag__report=report, delivery__destination=models.Delivery.DESTINATION_STORE)),
            Decimal("0"),
        )
        loaded = sum(
            (line.bag.tons for line in models.LoadingLine.objects.filter(bag__report=report)),
            Decimal("0"),
        )
        rows.append({"report": report, "bags": bags, "tons": tons,
                     "delivered": delivered, "loaded": loaded})
    ctx = _base(request, plant)
    ctx["rows"] = rows
    return render(request, "gcc/reports.html", ctx)


@login_required(login_url="dcp:login")
def reports_pdf(request, plant_code):
    """The same report as a printable PDF."""
    from gcc import pdf as gcc_pdf

    plant = _plant_or_404(request)
    content = gcc_pdf.shift_pdf(plant)
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="gcc-{plant.code}-shifts.pdf"'
    return response


@login_required(login_url="dcp:login")
def reports_xlsx(request, plant_code):
    """The shift report as an Excel file."""
    from gcc import exports as gcc_exports

    plant = _plant_or_404(request)
    content = gcc_exports.shift_workbook(plant)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="gcc-{plant.code}-shifts.xlsx"'
    return response


@login_required(login_url="dcp:login")
def users(request):
    """Users live outside the plants; this is the list they share."""
    from accounts.models import User

    return render(request, "gcc/users.html", {
        "rows": User.objects.order_by("username"),
        "plants": models.Plant.objects.all(),
    })
