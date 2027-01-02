"""church_views: moved verbatim out of dcp/views.py."""

import re
from decimal import Decimal

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _t
from dcp import pdf, rotation
from dcp.exports import records_workbook
from dcp.models.sales import trim_decimal
from dcp.models import WarehouseWasteReturn, ChurchBagProduction, ChurchAcidIssue, CHURCH_ACID_SOURCES, ChurchIndustrialConversion, ChurchIndustrialIssue, DeliveryLine, SackGroup, WarehouseReturn, Bag, DcpReport, LocalLoading, LoadingLine, Preparation, SalesInstalment


@login_required(login_url="dcp:login")
def _church_shift(request):
    """الوردية الحالية (أو اللي في ?report=) لتسجيلات بجزات الكنسه والصناعى."""
    current = rotation.shift_at(timezone.now())
    report = None
    chosen = request.GET.get("report") or ""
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



def _church_quantity(text):
    """الكمية: أرقام صحيحة أكبر من صفر، وإلا None."""
    text = (text or "").strip()
    return int(text) if text.isdigit() and int(text) > 0 else None



def _church_totals():
    """أرقام الشاشات: إنتاج الكنسه، التدوير، التسليم للمخزن، وصرف حمض الفسفوريك من كل مصدر."""
    production_total = ChurchBagProduction.objects.aggregate(total=Sum("quantity"))["total"] or 0
    conversion = ChurchIndustrialConversion.objects.aggregate(
        broom=Sum("broom_quantity"), industrial=Sum("industrial_quantity"),
    )
    broom_in = conversion["broom"] or 0
    industrial_out = conversion["industrial"] or 0
    store_delivered = ChurchIndustrialIssue.objects.aggregate(total=Sum("quantity"))["total"] or 0
    acid = {
        row["source"]: row["total"] or 0
        for row in ChurchAcidIssue.objects.values("source").annotate(total=Sum("quantity"))
    }
    acid_broom = acid.get("broom", 0)
    acid_industrial = acid.get("industrial", 0)
    acid_store_waste = acid.get("store_waste", 0)
    acid_floor = acid.get("floor", 0)
    # هادر المخزن وبجزات أرضية الإنتاج: كل واحد رصيد منفصل لوحده، ولسه مفيش
    # تسجيل بيدخّل عليهم، فالمتاح منهم صفر لحد ما مصدرهم يتحدد.
    # مرتجع الهادر للكنسة بيدخل الرصيد كسطر لوحده جانب إنتاج الكنسة.
    store_waste_in = (
        WarehouseWasteReturn.objects.filter(destination="kansa")
        .aggregate(total=Sum("quantity"))["total"] or 0
    )
    floor_in = 0
    return {
        "production_total": production_total,
        "broom_in_total": broom_in,
        "industrial_out_total": industrial_out,
        "store_delivered_total": store_delivered,
        "acid_total": sum(acid.values()),
        "acid_broom_total": acid_broom,
        "acid_industrial_total": acid_industrial,
        "acid_store_waste_total": acid_store_waste,
        "acid_floor_total": acid_floor,
        "broom_available": production_total - broom_in - acid_broom,
        "industrial_available": industrial_out - store_delivered - acid_industrial,
        "store_waste_available": store_waste_in - acid_store_waste,
        # أرضية الإنتاج بتتحسب عدد بجزات مش وزن: كل بجزة اتعملت ولسه ما اتسلّمتش
        # ولا اتعبّت شكاير، على رقم الـC.
        "floor_available": sum(len(numbers) for numbers in _floor_bags().values()),
    }



def _floor_bags():
    """بجزات أرضية الإنتاج: اتعملت ولسه ما اتسلّمتش ولا اتعبّت شكاير، على رقم الـC.

    البجزة بتتعرّف برقمها مع رقم الـC — «1» لوحدها مش بتفرّق بين 12C و13C.
    اللي اتسلّم كله أو اتعبّى شكاير بالكامل مش على الأرضية، واللي اتصرف منها
    قبل كده بيتشال من المتاح.
    """
    delivered = set(
        DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True)
    )
    packed_kg = {}
    for row in SackGroup.objects.values("source_bag", "sacks_count", "weight_per_sack_kg"):
        packed_kg[row["source_bag"]] = packed_kg.get(row["source_bag"], 0) + (
            row["sacks_count"] * row["weight_per_sack_kg"]
        )
    issued = {}
    for issue in ChurchAcidIssue.objects.filter(source="floor"):
        for part in (issue.bag_numbers or "").split(","):
            part = part.strip()
            if part.isdigit():
                issued.setdefault(str(issue.c_number or ""), set()).add(int(part))

    floor = {}
    for bag in Bag.objects.all().only("pk", "number", "c_number", "weight_kg"):
        if bag.pk in delivered:
            continue
        if packed_kg.get(bag.pk, 0) >= (bag.weight_kg or 1000):
            continue
        code = str(bag.c_number or "")
        if not code or bag.number in issued.get(code, set()):
            continue
        floor.setdefault(code, set()).add(bag.number)
    return floor


def _floor_bag_rows(only_available=False):
    """كل بجزة اتعملت: رقمها، رقم الـC، تصنيفها، وحالتها على أرضية الإنتاج.

    الحالات: متاحة (لسه على الأرضية)، اتعبّت شكاير، اتسلّمت للمخزن، اتصرفت
    لمصنع حمض الفسفوريك.

    only_available=True: شاشة الصرف بتعرض المتاح بس (اللي ليه مربع اختيار)،
    ومرتّب من الأحدث للأقدم — أعلى رقم بجزة فوق. الباقي بيتشاف في شاشته:
    المتصرف في استلام بجزات PA، والمتعبّى في بيانات الشكاير، والمتسلّم في
    سجلات التسليم.
    """
    delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
    packed_kg = {}
    for row in SackGroup.objects.values("source_bag", "sacks_count", "weight_per_sack_kg"):
        packed_kg[row["source_bag"]] = packed_kg.get(row["source_bag"], 0) + (
            row["sacks_count"] * row["weight_per_sack_kg"]
        )
    issued = set()
    for issue in ChurchAcidIssue.objects.filter(source="floor"):
        code = str(issue.c_number or "")
        for part in (issue.bag_numbers or "").split(","):
            part = part.strip()
            if part.isdigit():
                issued.add((code, int(part)))

    rows = []
    for bag in Bag.objects.all().only("pk", "number", "c_number", "weight_kg", "classification"):
        code = str(bag.c_number or "")
        if bag.pk in delivered:
            state = "delivered"
        elif packed_kg.get(bag.pk, 0) >= (bag.weight_kg or 1000):
            state = "packed"
        elif (code, bag.number) in issued:
            state = "issued"
        else:
            state = "available"
        rows.append({
            "number": bag.number,
            "c_number": code,
            "classification": bag.classification,
            "state": state,
            "key": f"{code}:{bag.number}",
        })
    if only_available:
        rows = [row for row in rows if row["state"] == "available"]
        rows.sort(key=lambda row: row["number"], reverse=True)
        return rows
    rows.sort(key=lambda row: (int(row["c_number"]) if row["c_number"].isdigit() else 0, row["number"]))
    return rows


def _church_balance(source, totals=None):
    """المتاح من الرصيد اللي المصدر ده بيتخصم منه."""
    t = totals or _church_totals()
    return {
        "broom": t["broom_available"],
        "industrial": t["industrial_available"],
        "store_waste": t["store_waste_available"],
        "floor": t["floor_available"],
    }.get(source, 0)



@login_required(login_url="dcp:login")
def church_production(request):
    """بجزات الكنسه والصناعى: تلات مربعات، كل مربع بيفتح صفحته."""
    report, current = _church_shift(request)
    return render(request, "dcp/church_production_hub.html", {
        "report": report,
        "shift": current,
        **_church_totals(),
    })



@login_required(login_url="dcp:login")
def church_production_new(request):
    """إنتاج بجزات الكنسه: كمية على وردية — من غير أرقام طن ولا C.

    بياناته لوحدها، مش مربوطة ببجزات المصنع ولا بدورة الأرقام.
    """
    report, current = _church_shift(request)

    if request.method == "POST":
        quantity = _church_quantity(request.POST.get("quantity"))
        if quantity is None:
            messages.error(request, _t("الكمية أرقام بس، وأكبر من صفر."))
            return redirect("dcp:church_production_new")
        ChurchBagProduction.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            quantity=quantity,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(request, _t("اتسجل إنتاج {a1} بجزة كنسه على وردية {a2}-{a3}.").format(a1=quantity, a2=current['group'], a3=current['slot']))
        return redirect("dcp:church_production_new")

    shift_rows = list(
        ChurchBagProduction.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchBagProduction.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_production.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **_church_totals(),
    })



@login_required(login_url="dcp:login")
def church_industrial_conversion(request):
    """تدوير بجزات الكنسه لصناعى: الكنسه الداخلة والصناعى الناتج على الوردية."""
    report, current = _church_shift(request)

    if request.method == "POST":
        broom = _church_quantity(request.POST.get("broom_quantity"))
        industrial = _church_quantity(request.POST.get("industrial_quantity"))
        if broom is None or industrial is None:
            messages.error(request, _t("كمية الكنسه الداخلة وكمية الصناعى الناتجة أرقام بس، وأكبر من صفر."))
            return redirect("dcp:church_industrial_conversion")
        broom_available = _church_totals()["broom_available"]
        if broom > broom_available:
            messages.error(
                request, _t("مينفعش: المتاح من بجزات الكنسه {a1} بجزة بس، والكمية المطلوبة للتدوير {a2}.").format(a1=broom_available, a2=broom),
            )
            return redirect("dcp:church_industrial_conversion")
        ChurchIndustrialConversion.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            broom_quantity=broom,
            industrial_quantity=industrial,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request, _t("اتسجل تدوير {a1} بجزة كنسه → {a2} بجزة صناعى على وردية {a3}-{a4}.").format(a1=broom, a2=industrial, a3=current['group'], a4=current['slot']),
        )
        return redirect("dcp:church_industrial_conversion")

    shift_rows = list(
        ChurchIndustrialConversion.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchIndustrialConversion.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_industrial_conversion.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_broom": sum(row.broom_quantity for row in shift_rows),
        "shift_industrial": sum(row.industrial_quantity for row in shift_rows),
        "all_broom": sum(row.broom_quantity for row in all_rows),
        "all_industrial": sum(row.industrial_quantity for row in all_rows),
        **_church_totals(),
    })



@login_required(login_url="dcp:login")
def church_industrial_issue(request):
    """تسليم البجزات الصناعى للمخزن: كمية بجزات صناعى بتتسلّم للمخزن على الوردية."""
    report, current = _church_shift(request)

    if request.method == "POST":
        quantity = _church_quantity(request.POST.get("quantity"))
        if quantity is None:
            messages.error(request, _t("الكمية أرقام بس، وأكبر من صفر."))
            return redirect("dcp:church_industrial_issue")
        available = _church_totals()["industrial_available"]
        if quantity > available:
            messages.error(
                request, _t("مينفعش: المتاح من بجزات الصناعى {a1} بجزة بس، والكمية المطلوبة {a2}.").format(a1=available, a2=quantity),
            )
            return redirect("dcp:church_industrial_issue")
        ChurchIndustrialIssue.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            quantity=quantity,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request, _t("اتسلّم {a1} بجزة صناعى للمخزن على وردية {a2}-{a3}.").format(a1=quantity, a2=current['group'], a3=current['slot']),
        )
        return redirect("dcp:church_industrial_issue")

    shift_rows = list(
        ChurchIndustrialIssue.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchIndustrialIssue.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_industrial_issue.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **_church_totals(),
    })



@login_required(login_url="dcp:login")
def church_acid_issue(request):
    """صرف البجزات لمصنع حمض الفسفوريك: كمية مع المصدر اللي بتتخصم منه."""
    report, current = _church_shift(request)
    sources = dict(CHURCH_ACID_SOURCES)
    totals = _church_totals()
    # كل مصدر في القايمة جنبه المتاح بتاعه دلوقتي — بيتحدث مع كل تحميل للصفحة.
    # «هادر المخزن» اتشال من الواجهة بكلمته. المصدر نفسه لسه في الموديل والبيانات،
    # فالصفوف القديمة اللي مصدرها store_waste زي ما هي.
    source_options = [
        (value, f"{_t(label)} · {_t('المتاح:')}\u00a0{_church_balance(value, totals)}")
        for value, label in CHURCH_ACID_SOURCES
        if value != "store_waste"
    ]
    floor = _floor_bags()
    floor_c_numbers = sorted(
        ((code, len(numbers)) for code, numbers in floor.items()),
        key=lambda item: int(item[0]) if item[0].isdigit() else 0,
    )

    if request.method == "POST":
        source = (request.POST.get("source") or "").strip()
        quantity = _church_quantity(request.POST.get("quantity"))
        if source not in sources:
            messages.error(request, _t("اختار المصدر اللي البجزات هتتصرف منه."))
            return redirect("dcp:church_acid_issue")
        # الصرف بالمربعات: كل بجزة متاحة ليها مربع، والمختار بيتصرف زي ما هو.
        # رقم C وأرقام البجزات بييجوا من الصفوف نفسها، والكتابة اليدوية لسه شغالة.
        ticked = request.POST.getlist("bag")
        if source == "floor" and ticked:
            by_c, bad = {}, []
            for key in ticked:
                code, _sep, number = key.partition(":")
                if not number.isdigit() or int(number) not in floor.get(code, set()):
                    bad.append(f"{code}C {number}".strip())
                else:
                    by_c.setdefault(code, set()).add(int(number))
            if bad:
                messages.error(
                    request,
                    _t("البجزات دي مش على أرضية الإنتاج دلوقتي: {a1}.").format(a1="، ".join(bad[:8])),
                )
                return redirect("dcp:church_acid_issue")
            note = (request.POST.get("note") or "").strip()[:160]
            for code, numbers in sorted(
                by_c.items(), key=lambda item: int(item[0]) if item[0].isdigit() else 0
            ):
                picked = sorted(numbers)
                ChurchAcidIssue.objects.create(
                    date=current["date"],
                    report=report,
                    shift_no=current["slot"],
                    shift_group=current["group"],
                    source="floor",
                    quantity=len(picked),
                    c_number=code,
                    bag_numbers=",".join(str(number) for number in picked),
                    note=note,
                    created_by=request.user,
                )
            total = sum(len(numbers) for numbers in by_c.values())
            messages.success(
                request,
                _t("اتصرف {a1} بجزة لمصنع حمض الفسفوريك من أرضية الإنتاج على وردية {a2}-{a3}.").format(
                    a1=total, a2=current["group"], a3=current["slot"],
                ),
            )
            return redirect("dcp:church_acid_issue")
        if source != "floor" and quantity is None:
            messages.error(request, _t("الكمية أرقام بس، وأكبر من صفر."))
            return redirect("dcp:church_acid_issue")
        if source == "floor":
            c_number = (request.POST.get("c_number") or "").strip()
            raw = (request.POST.get("bag_numbers") or "").strip()
            numbers = [part for part in re.split(r"[,\s،]+", raw) if part]
            if not numbers:
                messages.error(request, _t("اكتب أرقام البجزات اللي اتصرفت من أرضية الإنتاج."))
                return redirect("dcp:church_acid_issue")
            if c_number not in floor:
                messages.error(request, _t("اختار رقم C اللي عليه بجزات على أرضية الإنتاج."))
                return redirect("dcp:church_acid_issue")
            seen, bad = [], []
            for part in numbers:
                if not part.isdigit() or int(part) not in floor[c_number] or int(part) in seen:
                    bad.append(part)
                else:
                    seen.append(int(part))
            if bad:
                messages.error(
                    request,
                    _t("البجزات دي مش على أرضية الإنتاج تحت {a1}C: {a2}.").format(
                        a1=c_number, a2="، ".join(bad[:8]),
                    ),
                )
                return redirect("dcp:church_acid_issue")
            quantity = len(seen)
            bag_numbers = ",".join(str(number) for number in sorted(seen))
        else:
            c_number = ""
            bag_numbers = ""
        available = _church_balance(source, totals)
        if quantity > available:
            messages.error(
                request, _t("مينفعش: المتاح من {a1} {a2} بجزة بس، والكمية المطلوبة {a3}.").format(a1=sources[source], a2=available, a3=quantity),
            )
            return redirect("dcp:church_acid_issue")
        ChurchAcidIssue.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            source=source,
            quantity=quantity,
            c_number=c_number,
            bag_numbers=bag_numbers,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request, _t("اتصرف {a1} بجزة لمصنع حمض الفسفوريك من {a2} على وردية {a3}-{a4}.").format(a1=quantity, a2=sources[source], a3=current['group'], a4=current['slot']),
        )
        return redirect("dcp:church_acid_issue")

    shift_rows = list(
        ChurchAcidIssue.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchAcidIssue.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_acid_issue.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "sources": CHURCH_ACID_SOURCES,
        "source_options": source_options,
        "floor_c_numbers": floor_c_numbers,
        "floor_rows": _floor_bag_rows(only_available=True),
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **totals,
    })



def _bag_availability():
    """البجزات المتاحة على أرضية الإنتاج واللي في المخزن، سطر لكل بجزة.

    أرضية الإنتاج = اتعملت ولسه ما اتسلّمتش للمخزن ولا اتعّبت شكاير ولا
    اتصرفت لمصنع الحمض. المخزن = اللي اتسلّم ولسه فيه. المرتجع بيلغي سطر
    التسليم نفسه، فالبجزة بترجع متاحة تاني من غير خصم مزدوج.
    """
    delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
    packed = set(SackGroup.objects.values_list("source_bag_id", flat=True))
    issued_floor = set()
    for issue in ChurchAcidIssue.objects.filter(source="floor"):
        for part in (issue.bag_numbers or "").split(","):
            part = part.strip()
            if part.isdigit():
                issued_floor.add((str(issue.c_number or ""), int(part)))

    floor, store = [], []
    for bag in Bag.objects.select_related("report", "batch").order_by("number"):
        row = {
            "number": bag.number,
            "c_number": bag.c_number or "",
            "classification": (bag.classification or "").strip() or "—",
            "date": bag.report.date if bag.report_id else None,
            "shift": bag.report.shift_group if bag.report_id else "",
            "weight_kg": bag.weight_kg or Decimal("0"),
            "silo": bag.silo or "",
            "batch": bag.batch.code if bag.batch_id else "",
        }
        if bag.pk in delivered:
            store.append(row)
        elif bag.pk not in packed and (str(bag.c_number or ""), bag.number) not in issued_floor:
            floor.append(row)
    return floor, store


def _sack_availability():
    """مجموعات الشكاير على الأرضية واللي في المخزن، سطر لكل مجموعة."""
    delivery_of = {}
    for line in DeliveryLine.objects.exclude(sack_group=None).select_related("delivery", "delivery__report"):
        delivery_of[line.sack_group_id] = line.delivery
    floor, store = [], []
    for group in SackGroup.objects.select_related("report", "created_by").order_by(
        "packing_batch", "instalment_id", "opened_at", "pk"
    ):
        batch = (group.batch_code or "—").strip() or "—"
        row = {
            "batch": batch,
            "pallet_no": group.pallet_no,
            "count": group.sacks_count or 0,
            "weight_per_sack": group.weight_per_sack_kg or Decimal("0"),
            "classification": (group.classification or "").strip() or "—",
            "date": group.report.date if group.report_id else group.opened_at.date(),
            "shift": group.report.shift_group if group.report_id else "",
            "opened_at": group.opened_at,
            "who": _person_label(group.created_by),
            "source_bag": group.source_bag.label if group.source_bag_id else "",
        }
        row["tons"] = trim_decimal(
            Decimal(row["count"]) * Decimal(row["weight_per_sack"]) / Decimal("1000")
        )
        delivery = delivery_of.get(group.pk)
        row["state"] = "store" if delivery else "floor"
        row["state_label"] = _t("في المخزن") if row["state"] == "store" else _t("في الإنتاج")
        row["recv_date"] = delivery.delivered_at.date() if delivery else None
        row["recv_shift"] = (
            delivery.report.shift_group if delivery and delivery.report_id else ""
        )
        (store if delivery else floor).append(row)
    return floor, store


def _sack_tons(rows):
    """طن الشكاير = مجموع (عدد الشكاير × وزن الشيكارة) ÷ ١٠٠٠ — الشيكارة ٢٥ كجم."""
    kg = sum(
        (Decimal(row["count"] or 0) * Decimal(row["weight_per_sack"] or 0) for row in rows),
        Decimal("0"),
    )
    return trim_decimal(kg / Decimal("1000"))


def _sack_batch_rows(rows):
    """تجميع الشكاير على الباتش: الكمية بالطن، وهل اتسلّمت للمخزن ولا لسه."""
    tons, delivered, pending = {}, {}, {}
    for row in rows:
        label = row["batch"]
        tons[label] = tons.get(label, Decimal("0")) + (
            Decimal(row["count"] or 0) * Decimal(row["weight_per_sack"] or 0) / Decimal("1000")
        )
        if row["state"] == "store":
            delivered[label] = delivered.get(label, 0) + 1
        else:
            pending[label] = pending.get(label, 0) + 1
    out = []
    for label, value in sorted(tons.items(), key=lambda item: (-item[1], item[0])):
        if value <= 0:
            continue
        if delivered.get(label) and pending.get(label):
            status = _t("متسلّم جزئياً")
        elif delivered.get(label):
            status = _t("اتسلّمت للمخزن")
        else:
            status = _t("لسه ما اتسلّمتش")
        out.append({"label": label, "tons": trim_decimal(value), "status": status})
    return out


def _grouped(rows, field):
    """تجميع السطور على حقل واحد بعدد، الأكبر الأول."""
    counts = {}
    for row in rows:
        counts[row[field]] = counts.get(row[field], 0) + 1
    return [
        {"label": label, "count": count}
        for label, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if count > 0
    ]


def _stock_breakdown():
    """تفصيل أرصدة أرضية الإنتاج والمخزن: بجزات بالتصنيف، وشكاير بالباتش.

    اللي رصيده صفر مش بيتعرض.
    """
    floor_bags, store_bags = _bag_availability()
    floor_sacks, store_sacks = _sack_availability()

    return {
        "floor_bags": _grouped(floor_bags, "classification"),
        "floor_bags_total": len(floor_bags),
        "store_bags": _grouped(store_bags, "classification"),
        "store_bags_total": len(store_bags),
        "floor_sacks": _sack_batch_rows(floor_sacks),
        "floor_sacks_total": _sack_tons(floor_sacks),
        "store_sacks": _sack_batch_rows(store_sacks),
        "store_sacks_total": _sack_tons(store_sacks),
    }


def _order_state_labels():
    """أسماء حالات الطلبية — مصدر واحد للمربعات ولصفحة الطلبية."""
    return [
        ("all", _t("كل الطلبيات")),
        ("not_started", _t("طلبيات لم تبدأ")),
        ("preparing", _t("طلبيات قيد التجهيز")),
        ("ready", _t("طلبيات تم تجهيزها")),
        ("loading", _t("طلبيات قيد التحميل")),
        ("loaded", _t("طلبيات تم تحميلها")),
    ]


def _order_rows():
    """الطلبيات: صف لكل دفعة (باتش) في إخطارات التصدير.

    الكمية الكلية من الدفعة، والمتجهّز من أوزان البجزات المتجهزة عليها،
    والمحمّل من نفس البجزات لو اتحمّلت. التحميل مش مربوط بالإخطار، فالربط
    بيتم من البجزة → التجهيز → الدفعة.
    """
    loaded_bag_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    label_by_state = dict(_order_state_labels())
    rows = []
    instalments = (
        SalesInstalment.objects.select_related("notification")
        .filter(notification__kind="export")
        .order_by("notification__number", "position")
    )
    for inst in instalments:
        total = inst.quantity or Decimal("0")
        prepared = Decimal("0")
        loaded = Decimal("0")
        for prep in Preparation.objects.filter(instalment=inst).select_related("bag"):
            tons = prep.prepared_tons
            prepared += tons
            if prep.bag_id in loaded_bag_ids:
                loaded += tons
        prepared = min(prepared, total)
        loaded = min(loaded, total)
        # الحالة من الأرقام الأربعة، وأول شرط ينطبق هو الحالة:
        # اتحمّلت كلها ← قيد التحميل ← جاهزة للتحميل ← قيد التجهيز ← لم تبدأ.
        if total > 0 and loaded >= total:
            state = "loaded"
        elif loaded > 0 and loaded < total:
            state = "loading"
        elif total > 0 and prepared >= total and loaded == 0:
            state = "ready"
        elif prepared > 0:
            state = "preparing"
        else:
            state = "not_started"
        rows.append({
            "instalment_id": inst.pk,
            "label": f"{inst.notification.kind_label} {inst.notification.number} — {inst.notification.customer_name}",
            "number": inst.notification.number,
            "customer": inst.notification.customer_name,
            "pi": inst.pi,
            "batch": inst.batch_no or "—",
            "total": total,
            "prepared": prepared,
            "prepare_left": total - prepared,
            "loaded": loaded,
            "load_left": total - loaded,
            "state": state,
            "state_label": label_by_state.get(state, ""),
            "done": total > 0 and (total - loaded) <= 0,
        })
    return rows



def _person_label(user):
    """اللي سجّل الحركة: اسم الحساب اللي دخلها."""
    if user is None:
        return "—"
    name = (user.get_full_name() or "").strip() or user.username
    role = getattr(user, "role_label", "") or ""
    return f"{name} · {role}" if role else name


def _order_detail(rows):
    """تفصيل الطلبية: لكل دفعة البجزات اللي اتجهزت واللي اتحمّلت.

    رقم البجزة وتصنيفها ووزنها، ووقت التجهيز ومين سجّله، ووقت التحميل ومين
    سجّله. التحميل بيتقرا من البجزة نفسها (نفس أساس عمود «ما تم تحميله»)،
    لأن سطر التحميل مش مربوط بالإخطار ولا بالدفعة.
    """
    detail = []
    for row in rows:
        preps = list(
            Preparation.objects.filter(instalment_id=row["instalment_id"])
            .select_related("bag", "created_by")
            .order_by("prepared_at")
        )
        bag_ids = [prep.bag_id for prep in preps]
        loading_lines = {
            line.bag_id: line
            for line in LoadingLine.objects.filter(bag_id__in=bag_ids)
            .select_related("loading", "loading__created_by", "loading__customer")
        }
        prep_lines, load_lines = [], []
        for prep in preps:
            bag = prep.bag
            tons = prep.prepared_tons
            common = {
                "number": bag.number,
                "c_number": bag.c_number or "",
                "classification": (bag.classification or "").strip() or "—",
                "tons": tons,
            }
            prep_lines.append({
                **common,
                "when": prep.prepared_at,
                "who": _person_label(prep.created_by),
                "packing_batch": prep.packing_batch or "",
            })
            line = loading_lines.get(prep.bag_id)
            if line is not None:
                load_lines.append({
                    **common,
                    "when": line.loading.loaded_at,
                    "who": _person_label(line.loading.created_by),
                    "container": line.loading.container_no or "",
                    "customer": line.loading.customer.name if line.loading.customer_id else "",
                })
        detail.append({
            **{key: row[key] for key in (
                "label", "pi", "batch", "total", "prepared", "prepare_left", "loaded", "load_left", "state",
            )},
            "prep_lines": prep_lines,
            "load_lines": load_lines,
            "prep_tons": sum((line["tons"] for line in prep_lines), Decimal("0")),
            "load_tons": sum((line["tons"] for line in load_lines), Decimal("0")),
        })
    return detail


def _shift_caption(moment):
    """الوردية اللي الحركة حصلت فيها: المجموعة واسم الوردية، زي «A — أولى»."""
    if moment is None:
        return ""
    shift = rotation.shift_at(moment)
    return f"{shift['group']} — {shift['slot_label']}"


def _order_bags(instalment_id):
    """بجزات الطلبية: كل بجزة اتجهزت على الدفعة، ومعاها تاريخها وورديتها.

    تاريخ الإنتاج وورديته من تقرير المصنع اللي البجزة اتولدت فيه، والتجهيز من
    سطر التجهيز، والتحميل من سطر التحميل بتاع البجزة نفسها (مش مربوط بالإخطار).
    البجزة اللي ما اتحمّلتش بيفضل تاريخ تحميلها وورديتها والقائم بالتحميل فاضيين.
    """
    preps = list(
        Preparation.objects.filter(instalment_id=instalment_id)
        .select_related("bag", "bag__report", "created_by")
        .order_by("bag__number")
    )
    bag_ids = [prep.bag_id for prep in preps]
    loadings = {
        line.bag_id: line
        for line in LoadingLine.objects.filter(bag_id__in=bag_ids)
        .select_related("loading", "loading__created_by")
    }
    rows = []
    for prep in preps:
        bag = prep.bag
        report = bag.report if bag.report_id else None
        line = loadings.get(prep.bag_id)
        loading = line.loading if line is not None else None
        rows.append({
            "number": bag.number,
            "c_number": bag.c_number or "",
            "classification": (bag.classification or "").strip() or "—",
            "produced_on": report.date if report is not None else None,
            "produced_shift": f"{report.shift_group} — {report.shift_label}" if report is not None else "",
            "prepared_on": prep.prepared_at,
            "prepared_shift": _shift_caption(prep.prepared_at),
            "loaded_on": loading.loaded_at if loading is not None else None,
            "loaded_shift": _shift_caption(loading.loaded_at) if loading is not None else "",
            "loader": _person_label(loading.created_by) if loading is not None else "",
            "tons": (bag.weight_kg or Decimal("0")) / Decimal("1000"),
        })
    return rows


ORDER_STATE_KEYS = ("all", "not_started", "preparing", "ready", "loading", "loaded")


def _orders_context(request, state=None):
    """حالة الطلبيات: الأرقام والمربعات، وفلتر الحالة والبحث، وتفصيل الطلبية.

    الحالة بتيجي من المسار في صفحة الحالة، ومن ?state= في صفحة /orders/.
    """
    order_rows = _order_rows()
    order_states = _order_state_labels()
    state_keys = [key for key, _label in order_states]
    orders_state = state or request.GET.get("state") or "all"
    if orders_state not in state_keys:
        orders_state = "all"
    orders_q = (request.GET.get("q") or "").strip()
    orders_visible = [
        row for row in order_rows
        if orders_state == "all" or row["state"] == orders_state
    ]
    if orders_q:
        needle = orders_q.casefold()
        orders_visible = [
            row for row in orders_visible
            if needle in row["label"].casefold()
            or needle in str(row["batch"]).casefold()
            or needle in (row["pi"] or "").casefold()
        ]
    order_detail = _order_detail(orders_visible) if orders_q else []
    order_boxes = [
        {
            "key": key,
            "label": label,
            "count": sum(1 for row in order_rows if key == "all" or row["state"] == key),
            "tons": sum(
                (row["total"] for row in order_rows if key == "all" or row["state"] == key),
                Decimal("0"),
            ),
        }
        for key, label in order_states
    ]
    state_label = dict(order_states).get(orders_state, "")
    state_box = next((box for box in order_boxes if box["key"] == orders_state), order_boxes[0])
    return {
        "order_rows": order_rows,
        "order_boxes": order_boxes,
        "orders_state": orders_state,
        "orders_state_label": state_label,
        "orders_state_box": state_box,
        "orders_q": orders_q,
        "orders_visible": orders_visible,
        "order_detail": order_detail,
    }


def _warehouse_log():
    """سطور الداخل والخارج وأرقام أرصدة المخزن — مصدر واحد للصفحة وللتصدير.

    الداخل: سطور التسليم للمخزن (بجزات وشكاير) + تسليم البجزات الصناعى.
    الخارج: مرتجع من المخزن. المرتجع بيلغي سطر التسليم نفسه، فالرصيد مش
    بيتخصم منه مرتين — المرتجع بيظهر في سجل الخارج بس.
    """
    church = _church_totals()
    lines = list(
        DeliveryLine.objects.select_related("bag", "sack_group", "delivery")
        .filter(delivery__destination="STORE")
    )
    bag_lines = [line for line in lines if line.bag_id]
    sack_lines = [line for line in lines if line.sack_group_id]
    sacks_in = sum(
        (
            Decimal(line.sack_group.sacks_count or 0)
            * Decimal(line.sack_group.weight_per_sack_kg or 0)
            / Decimal("1000")
            for line in sack_lines
        ),
        Decimal("0"),
    )

    church_deliveries = list(ChurchIndustrialIssue.objects.all())
    industrial_in = sum(row.quantity for row in church_deliveries)
    returns = list(WarehouseReturn.objects.select_related("bag", "sack_group", "created_by")[:300])

    entries = []
    for line in bag_lines:
        entries.append({
            "when": line.delivery.delivered_at,
            "date": line.delivery.delivered_at.date(),
            "kind": _t("بجزة"),
            "quantity": 1,
            "reference": f"{_t('تسليم البجزات للمخزن')} — {line.bag.label}",
        })
    for line in sack_lines:
        entries.append({
            "when": line.delivery.delivered_at,
            "date": line.delivery.delivered_at.date(),
            "kind": _t("شكاير (طن)"),
            "quantity": trim_decimal(
                Decimal(line.sack_group.sacks_count or 0)
                * Decimal(line.sack_group.weight_per_sack_kg or 0)
                / Decimal("1000")
            ),
            "reference": _t("تسليم الشكاير للمخزن"),
        })
    for row in church_deliveries:
        entries.append({
            "when": row.created_at,
            "date": row.date,
            "kind": _t("بجزات صناعى"),
            "quantity": row.quantity,
            "reference": _t("تسليم البجزات الصناعى للمخزن"),
        })
    entries.sort(key=lambda row: row["when"], reverse=True)

    exits = []
    for record in returns:
        exits.append({
            "when": record.returned_at,
            "date": record.returned_at.date(),
            "kind": _t("مرتجع من المخزن") + " — " + (_t("بجزة") if record.kind == "bag" else _t("شكاير (طن)")),
            "quantity": 1 if record.kind == "bag" else record.tons,
            "reference": f"{_t('طن')} {record.ton_number}" + (f" · C {record.c_number}" if record.c_number else ""),
        })
    exits.sort(key=lambda row: row["when"], reverse=True)

    balance_rows = _balance_rows(church, industrial_in, sacks_in, len(bag_lines))
    return {
        "entries": entries,
        "exits": exits,
        "balance_rows": balance_rows,
        "total_in": sum(row["in_total"] for row in balance_rows),
        "total_out": sum(row["out_total"] for row in balance_rows),
        "total_balance": sum(row["balance"] for row in balance_rows),
    }


STOCK_SECTION_TITLES = {
    "floor-bags": "أرضية الإنتاج — بجزات حسب التصنيف",
    "floor-sacks": "أرضية الإنتاج — شكاير حسب الباتش",
    "floor-kansa": "أرضية الإنتاج — بجزات الكنسة",
    "floor-industrial": "بجزات الصناعى",
    "industrial-floor": "بجزات الصناعى — أرضية الإنتاج",
    "industrial-store": "بجزات الصناعى — رصيد المخزن",
    "store-bags": "المخزن — بجزات حسب التصنيف",
    "store-sacks": "المخزن — شكاير حسب الباتش",
    "balances": "أرصدة المخزن",
    "entries": "اللي دخل المخزن",
    "exits": "اللي خرج من المخزن",
    "local": "تحميلات المحلى",
}


@login_required(login_url="dcp:login")
def stock_section(request, section):
    """صفحة قسم واحد من الأرصدة والمخزون: كل اللي يخصه في مكان واحد — للعرض بس."""
    if section not in STOCK_SECTION_TITLES:
        raise Http404("قسم مش موجود")
    title = _t(STOCK_SECTION_TITLES[section])
    breakdown = _stock_breakdown()
    context = {
        "shift": rotation.shift_at(timezone.now()),
        "title": title,
        "section": section,
        "kind": section.split("-")[-1],
    }
    if section in ("floor-bags", "store-bags"):
        bags = _bag_availability()[0 if section == "floor-bags" else 1]
        chosen = (request.GET.get("cls") or "").strip()
        rows = [row for row in bags if not chosen or row["classification"] == chosen]
        context.update({
            "classes": _grouped(bags, "classification"),
            "chosen_class": chosen,
            "columns": BAG_COLUMNS,
            "rows": [
                [row["number"], row["c_number"], row["classification"],
                 row["date"].strftime("%d/%m/%Y") if row["date"] else "", row["shift"]]
                for row in rows
            ],
        })
    elif section in ("floor-sacks", "store-sacks"):
        sacks = _sack_availability()[0 if section == "floor-sacks" else 1]
        context.update({
            "sack_batches": _sack_batch_rows(sacks),
            "sacks_total": _sack_tons(sacks),
        })
    elif section == "floor-kansa":
        church = _church_totals()
        context.update({
            "summary": [
                (_t("إنتاج الكنسة"), f"{church['production_total']} {_t('طن')}"),
                (_t("دخل التدوير"), f"{church['broom_in_total']} {_t('طن')}"),
                (_t("صرف لمصنع الحمض"), f"{church['acid_broom_total']} {_t('طن')}"),
                (_t("المتاح على الأرضية"), f"{church['broom_available']} {_t('طن')}"),
            ],
            "kansa_rows": [
                {
                    "date": row.date,
                    "shift": f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
                    "quantity": row.quantity,
                    "note": row.note,
                    "who": _person_label(row.created_by),
                }
                for row in ChurchBagProduction.objects.select_related("created_by").order_by("-date", "-id")
            ],
        })
    elif section == "floor-industrial":
        church = _church_totals()
        context.update({
            "hub_tiles": [
                {"key": "industrial-floor", "title": _t("أرضية الإنتاج"),
                 "hint": _t("الصناعى الناتج من التدوير واللي لسه ما اتسلّمش للمخزن."),
                 "count": f"{church['industrial_available']} {_t('طن')}"},
                {"key": "industrial-store", "title": _t("رصيد المخزن"),
                 "hint": _t("الصناعى المسلَّم للمخزن واللي لسه فيه."),
                 "count": f"{church['store_delivered_total'] - church['acid_industrial_total']} {_t('طن')}"},
            ],
        })
    elif section == "industrial-floor":
        church = _church_totals()
        context.update({
            "summary": [
                (_t("إنتاج الصناعى"), f"{church['industrial_out_total']} {_t('طن')}"),
                (_t("مسلَّم للمخزن"), f"{church['store_delivered_total']} {_t('طن')}"),
                (_t("صرف لمصنع الحمض"), f"{church['acid_industrial_total']} {_t('طن')}"),
                (_t("المتاح على الأرضية"), f"{church['industrial_available']} {_t('طن')}"),
            ],
            "conversion_rows": [
                {
                    "date": row.date,
                    "shift": f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
                    "broom": row.broom_quantity,
                    "industrial": row.industrial_quantity,
                    "who": _person_label(row.created_by),
                }
                for row in ChurchIndustrialConversion.objects.select_related("created_by").order_by("-date", "-id")
            ],
        })
    elif section == "industrial-store":
        church = _church_totals()
        context.update({
            "summary": [
                (_t("مسلَّم للمخزن"), church["store_delivered_total"]),
                (_t("صرف من المخزن لمصنع الحمض"), church["acid_industrial_total"]),
                (_t("الرصيد في المخزن"), church["store_delivered_total"] - church["acid_industrial_total"]),
            ],
            "issue_rows": [
                {
                    "date": row.date,
                    "shift": f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
                    "quantity": row.quantity,
                    "who": _person_label(row.created_by),
                }
                for row in ChurchIndustrialIssue.objects.select_related("created_by").order_by("-date", "-id")
            ],
        })
    elif section == "balances":
        context.update(_warehouse_log())
    elif section == "entries":
        context["entries"] = _warehouse_log()["entries"]
    elif section == "exits":
        context["exits"] = _warehouse_log()["exits"]
    else:
        local_rows = _local_rows()
        context.update({
            "local_rows": local_rows,
            "local_net_tons": sum((row["net"] for row in local_rows), Decimal("0")) / Decimal("1000"),
        })
    return render(request, "dcp/stock_section.html", context)


@login_required(login_url="dcp:login")
def store_warehouse(request):
    """الأرصدة والمخزون: مربعات، وكل مربع بيفتح صفحة القسم اللي يخصه — للعرض بس."""
    breakdown = _stock_breakdown()
    log = _warehouse_log()
    orders = _orders_context(request)
    local_rows = _local_rows()
    local_net_tons = sum((row["net"] for row in local_rows), Decimal("0")) / Decimal("1000")
    tiles = [
        {"key": "floor-bags", "title": _t("أرضية الإنتاج — بجزات"),
         "hint": _t("البجزات اللي اتعملت ولسه ما اتسلّمتش للمخزن، حسب التصنيف."),
         "count": f"{breakdown['floor_bags_total']} {_t('طن')}"},
        {"key": "floor-sacks", "title": _t("أرضية الإنتاج — شكاير"),
         "hint": _t("مجموعات الشكاير اللي على الأرضية، حسب الباتش."),
         "count": f"{breakdown['floor_sacks_total']} {_t('طن')}"},
        {"key": "floor-kansa", "title": _t("أرضية الإنتاج — كنسة"),
         "hint": _t("بجزات الكنسة اللي اتعملت، واللي دخل تدوير واللي اتصرف لمصنع الحمض."),
         "count": f"{_church_totals()['broom_available']} {_t('طن')}"},
        {"key": "floor-industrial", "title": _t("بجزات الصناعى"),
         "hint": _t("الصناعى على أرضية الإنتاج وفي المخزن — في صفحة واحدة."),
         "count": (f"{_church_totals()['industrial_available']} {_t('طن')} {_t('على الأرضية')}"
                   f" · {_church_totals()['store_delivered_total']} {_t('طن')} {_t('في المخزن')}")},
        {"key": "store-bags", "title": _t("المخزن — بجزات"),
         "hint": _t("البجزات المسلَّمة واللي لسه في المخزن، حسب التصنيف."),
         "count": f"{breakdown['store_bags_total']} {_t('طن')}"},
        {"key": "store-sacks", "title": _t("المخزن — شكاير"),
         "hint": _t("مجموعات الشكاير اللي في المخزن، حسب الباتش."),
         "count": f"{breakdown['store_sacks_total']} {_t('طن')}"},
        {"key": "orders", "title": _t("متابعة طلبيات التصدير"),
         "hint": _t("سبع حالات للطلبيات، والبحث عن طلبية برقمها."),
         "count": f"{orders['order_boxes'][0]['count']} {_t('طلبية')}"},
        {"key": "local", "title": _t("تحميلات المحلى"),
         "hint": _t("قوائم التحميل المحلي بالعميل والعربية والأوزان."),
         "count": f"{len(local_rows)} {_t('قائمة')}"},
    ]
    return render(request, "dcp/store_warehouse.html", {
        "shift": rotation.shift_at(timezone.now()),
        "tiles": tiles,
    })




def _balance_rows(church, industrial_in, sacks_in, bags_in):
    """أرصدة المخزن: بجزات الكنيسة والصناعى والشكاير وبجزات المصنع."""
    return [
        {
            "label": _t("بجزات الكنسة (طن)"),
            "source": _t("إنتاج الكنسة ناقص التدوير وناقص الصرف لمصنع الحمض — رصيد الكنيسة مش حركة مخزن"),
            "in_total": church["production_total"], "out_total": church["broom_in_total"] + church["acid_broom_total"],
            "balance": church["broom_available"],
        },
        {
            "label": _t("بجزات الصناعى (طن)"),
            "source": _t("تسليم البجزات الصناعى للمخزن (موديول البجزات)"),
            "in_total": industrial_in, "out_total": 0, "balance": industrial_in,
        },
        {
            "label": _t("الشكائر (طن)"),
            "source": _t("تسليم الشكاير للمخزن (مجموعات الشكاير)"),
            "in_total": sacks_in, "out_total": 0, "balance": sacks_in,
        },
        {
            "label": _t("بجزات المصنع (طن)"),
            "source": _t("تسليم البجزات للمخزن"),
            "in_total": bags_in, "out_total": 0, "balance": bags_in,
        },
    ]


def _local_rows():
    """قوائم التحميل المحلي: التاريخ والعميل والعربية وأوزان فرش/بالتات."""
    rows_out = []
    for local in (
        LocalLoading.objects.select_related("customer", "created_by")
        .prefetch_related("rows")
        .order_by("-created_at")[:200]
    ):
        rows = list(local.rows.all())
        broom = sum((row.net_wt for row in rows if row.loading_type == "فرش"), Decimal("0"))
        pallets = sum((row.net_wt for row in rows if row.loading_type == "بالتات"), Decimal("0"))
        gross = sum((row.gross_wt for row in rows), Decimal("0"))
        net = sum((row.net_wt for row in rows), Decimal("0"))
        rows_out.append({
            "date": local.date,
            "customer": local.customer_name or (local.customer.name if local.customer_id else "—"),
            "car": local.car_number,
            "section": local.get_section_display(),
            "broom": broom,
            "pallets": pallets,
            "gross": gross,
            "net": net,
            "broom_tons": trim_decimal(broom / Decimal("1000")),
            "pallets_tons": trim_decimal(pallets / Decimal("1000")),
            "gross_tons": trim_decimal(gross / Decimal("1000")),
            "net_tons": trim_decimal(net / Decimal("1000")),
            "who": _person_label(local.created_by),
            "chemist": local.qc_chemist_name,
        })
    return rows_out


STOCK_DETAIL_SECTIONS = ("floor-bags", "store-bags", "floor-sacks", "store-sacks")

BAG_COLUMNS = ("رقم البجزة", "C", "التصنيف", "تاريخ الإنتاج", "الوردية")
SACK_COLUMNS = ("رقم البالته", "الباتش", "التصنيف", "الحالة", "تاريخ الإنتاج", "وردية الإنتاج", "مين سجلها")
SACK_STORE_COLUMNS = ("رقم البالته", "الباتش", "التصنيف", "الحالة", "تاريخ الاستلام", "وردية الاستلام", "مين سجلها")


def _stock_detail(section, key):
    """سطور تفصيل قسم من الأرصدة: بجزات تصنيف معيّن أو شكاير باتش معيّن."""
    if section not in STOCK_DETAIL_SECTIONS:
        raise Http404("قسم مش موجود")
    floor_bags, store_bags = _bag_availability()
    floor_sacks, store_sacks = _sack_availability()
    if section in ("floor-bags", "store-bags"):
        bags = floor_bags if section == "floor-bags" else store_bags
        mine = [row for row in bags if not key or row["classification"] == key]
        rows = [
            [row["number"], row["c_number"], row["classification"],
             row["date"].strftime("%d/%m/%Y") if row["date"] else "", row["shift"]]
            for row in mine
        ]
        where = "أرضية الإنتاج" if section == "floor-bags" else "المخزن"
        label = f"{_t(where)} — {_t('بجزات')}" + (f" {key}" if key else "")
        return label, BAG_COLUMNS, rows
    sacks = floor_sacks if section == "floor-sacks" else store_sacks
    mine = [row for row in sacks if row["batch"] == key]
    if section == "floor-sacks":
        rows = [
            [row["pallet_no"] if row["pallet_no"] is not None else "—", row["batch"],
             row["classification"], row["state_label"],
             row["date"].strftime("%d/%m/%Y") if row["date"] else "", row["shift"], row["who"]]
            for row in mine
        ]
        columns = SACK_COLUMNS
    else:
        rows = [
            [row["pallet_no"] if row["pallet_no"] is not None else "—", row["batch"],
             row["classification"], row["state_label"],
             row["recv_date"].strftime("%d/%m/%Y") if row["recv_date"] else "",
             row["recv_shift"], row["who"]]
            for row in mine
        ]
        columns = SACK_STORE_COLUMNS
    where = "أرضية الإنتاج" if section == "floor-sacks" else "المخزن"
    return f"{_t(where)} — {_t('شكاير')} {key}", columns, rows


@login_required(login_url="dcp:login")
def stock_detail(request, section, key):
    """جدول تفصيل قسم: البجزات المتاحة في تصنيف، أو الشكاير في باتش — للعرض بس."""
    title, columns, rows = _stock_detail(section, key)
    return render(request, "dcp/stock_detail.html", {
        "title": title,
        "section": section,
        "key": key,
        "columns": columns,
        "rows": rows,
        "rows_count": len(rows),
    })


def _stock_export_table(table, request):
    """(العنوان، الأعمدة، السطور) لجدول من جداول الأرصدة — نفس اللي على الشاشة."""
    key = (request.GET.get("key") or "").strip()
    if table in STOCK_DETAIL_SECTIONS:
        # تصدير قسم الشكاير من غير باتش محدّد = نفس جدول «حسب الباتش» اللي على الشاشة.
        if key or table not in ("floor-sacks", "store-sacks"):
            return _stock_detail(table, key)
    breakdown = _stock_breakdown()
    if table == "floor-bags":
        return "أرضية الإنتاج — بجزات حسب التصنيف", ("التصنيف", "الطن"), [
            [row["label"], row["count"]] for row in breakdown["floor_bags"]
        ]
    if table == "store-bags":
        return "المخزن — بجزات حسب التصنيف", ("التصنيف", "الطن"), [
            [row["label"], row["count"]] for row in breakdown["store_bags"]
        ]
    if table == "floor-sacks":
        return "أرضية الإنتاج — شكاير حسب الباتش", ("الباتش", "الكمية (طن)", "التسليم"), [
            [row["label"], row["tons"], row["status"]] for row in breakdown["floor_sacks"]
        ]
    if table == "store-sacks":
        return "المخزن — شكاير حسب الباتش", ("الباتش", "الكمية (طن)", "التسليم"), [
            [row["label"], row["tons"], row["status"]] for row in breakdown["store_sacks"]
        ]
    if table == "floor-kansa":
        rows = ChurchBagProduction.objects.select_related("created_by").order_by("-date", "-id")
        return "أرضية الإنتاج — بجزات الكنسة", ("التاريخ", "الوردية", "الكمية (طن)", "ملاحظات", "اللي سجّله"), [
            [row.date.strftime("%d/%m/%Y"),
             f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
             row.quantity, row.note, _person_label(row.created_by)]
            for row in rows
        ]
    if table == "floor-industrial":
        rows = ChurchIndustrialConversion.objects.select_related("created_by").order_by("-date", "-id")
        return "أرضية الإنتاج — بجزات الصناعى", ("التاريخ", "الوردية", "بجزات الكنسة الداخلة (طن)", "بجزات الصناعى الناتجة (طن)", "اللي سجّله"), [
            [row.date.strftime("%d/%m/%Y"),
             f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
             row.broom_quantity, row.industrial_quantity, _person_label(row.created_by)]
            for row in rows
        ]
    if table == "floor-industrial-issues":
        rows = ChurchIndustrialIssue.objects.select_related("created_by").order_by("-date", "-id")
        return "تسليم البجزات الصناعى للمخزن", ("التاريخ", "الوردية", "الكمية (طن)", "اللي سجّله"), [
            [row.date.strftime("%d/%m/%Y"),
             f"{row.shift_group}-{row.shift_no}" if row.shift_group else str(row.shift_no),
             row.quantity, _person_label(row.created_by)]
            for row in rows
        ]
    if table in ("entries", "exits"):
        log = _warehouse_log()
        rows = log["entries"] if table == "entries" else log["exits"]
        columns = ("#", "النوع", "الكمية", "التاريخ", "المرجع")
        title = "اللي دخل المخزن" if table == "entries" else "اللي خرج من المخزن"
        return title, columns, [
            [index, row["kind"], row["quantity"], row["date"].strftime("%d/%m/%Y"), row["reference"]]
            for index, row in enumerate(rows, start=1)
        ]
    if table == "balances":
        church = _church_totals()
        lines = list(DeliveryLine.objects.filter(delivery__destination="STORE"))
        rows = _balance_rows(
            church,
            sum(row.quantity for row in ChurchIndustrialIssue.objects.all()),
            sum((line.sack_group.sacks_count or 0) for line in lines if line.sack_group_id),
            sum(1 for line in lines if line.bag_id),
        )
        columns = ("النوع", "داخل", "خارج", "الرصيد")
        return "أرصدة المخزن", columns, [
            [row["label"], row["in_total"], row["out_total"], row["balance"]] for row in rows
        ]
    if table == "local":
        rows = _local_rows()
        columns = ("التاريخ", "العميل", "العربية", "القسم", "فرش (طن)", "بالتات (طن)", "Gross WT (طن)", "Net WT (طن)", "اللي سجّلها")
        return "تحميلات المحلى", columns, [
            [row["date"].strftime("%d/%m/%Y"), row["customer"], row["car"], row["section"],
             row["broom_tons"], row["pallets_tons"],
             row["gross_tons"], row["net_tons"], row["who"]]
            for row in rows
        ]
    if table == "orders":
        orders = _orders_context(request)
        columns = ("#", "رقم الإخطار", "PI Number", "الباتش", "الكمية")
        return "متابعة طلبيات التصدير", columns, [
            [index, row["number"], row["pi"] or "", row["batch"], trim_decimal(row["total"])]
            for index, row in enumerate(orders["orders_visible"], start=1)
        ]
    if table == "order-detail":
        orders = _orders_context(request)
        columns = ("الطلبية", "الباتش", "رقم البجزة", "C", "التصنيف", "الوزن (طن)", "التاريخ", "الوقت", "اللي سجّله")
        rows = []
        for batch in orders["order_detail"]:
            for line in batch["prep_lines"]:
                rows.append([
                    batch["label"], batch["batch"], line["number"], line["c_number"], line["classification"],
                    trim_decimal(line["tons"]), line["when"].strftime("%d/%m/%Y"), line["when"].strftime("%H:%M"),
                    line["who"],
                ])
        return "تفصيل الطلبية — التجهيز", columns, rows
    raise Http404("جدول مش موجود")


@login_required(login_url="dcp:login")
def stock_export(request, table, fmt):
    """إكسيل أو PDF لأي جدول فيه أرقام في الأرصدة والمخزون أو في الطلبيات."""
    title, columns, rows = _stock_export_table(table, request)
    name = _t(title)
    columns = [_t(column) for column in columns]
    if fmt == "pdf":
        content = pdf.table_pdf(name, list(columns), rows)
        content_type = "application/pdf"
        filename = f"qualiphos-{table}.pdf"
    elif fmt == "xlsx":
        content = records_workbook(name, list(columns), rows)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"qualiphos-{table}.xlsx"
    else:
        raise Http404("صيغة مش موجودة")
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="dcp:login")
def export_orders(request):
    """متابعة طلبيات التصدير: مربعات الحالات والبحث عن طلبية برقمها — للعرض بس.

    الجدول مش على صفحة الأرصدة، هو هنا: المربعات بتختار الحالة، ومربع البحث
    بيكتب فيه رقم الطلبية فيجيب دفعاتها وتفصيل كل دفعة.
    """
    current = rotation.shift_at(timezone.now())
    orders = _orders_context(request)
    return render(request, "dcp/export_orders.html", {
        "shift": current,
        **orders,
    })



@login_required(login_url="dcp:login")
def export_orders_state(request, state):
    """صفحة حالة واحدة من طلبيات التصدير — كل مربع بيفتح صفحته."""
    if state not in ORDER_STATE_KEYS:
        raise Http404("حالة مش موجودة")
    current = rotation.shift_at(timezone.now())
    orders = _orders_context(request, state=state)
    return render(request, "dcp/export_orders.html", {
        "shift": current,
        **orders,
    })


@login_required(login_url="dcp:login")
def export_order_detail(request, instalment_id):
    """صفحة الطلبية: بياناتها فوق، وتحتها بجزاتها بأرقامها وتواريخها ووردياتها."""
    order = next((row for row in _order_rows() if row["instalment_id"] == instalment_id), None)
    if order is None:
        raise Http404("طلبية مش موجودة")
    bags = _order_bags(instalment_id)
    return render(request, "dcp/export_order_detail.html", {
        "shift": rotation.shift_at(timezone.now()),
        "order": order,
        "bags": bags,
        "bag_tons": sum((bag["tons"] for bag in bags), Decimal("0")),
    })


@login_required(login_url="dcp:login")
def church_waste_store(request):
    """هادر مخزن: صفحة فاضية — المحتوى هيتحدد بعدين."""
    return render(request, "dcp/church_placeholder.html", {"title": _t("هادر مخزن")})



@login_required(login_url="dcp:login")
def church_waste_production(request):
    """هادر إنتاج: صفحة فاضية — المحتوى هيتحدد بعدين."""
    return render(request, "dcp/church_placeholder.html", {"title": _t("هادر إنتاج")})

