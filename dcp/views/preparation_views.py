"""preparation_views: moved verbatim out of dcp/views.py."""

import re
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext as _t
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from dcp import rotation
from dcp.models import wasted_numbers, DeliveryLine, LoadingLine, Preparation, SackGroup, PREPARATION_SECTIONS, Bag, SalesNotification, WarehouseWaste, WarehouseWasteReturn, trim_decimal
from .common_views import json_for_script, _shift_guard, _shift_report, sacks_tons, _ton_rows
from dcp.services import packing_side
from dcp.services import preparation as prep_service


PREP_SECTIONS = {
    "bags_export": {
        "name": "تجهيز بجزات التصدير", "kind": "export", "sacks": False, "notice": True,
        "hint": "الطن لازم يكون متسلّم بجزات، ومش متجهّز قبل كده، ومش متحمّل، وباتشه باتش الدفعة.",
    },
    "sacks_export": {
        "name": "تجهيز شكاير التصدير", "kind": "export", "sacks": True, "notice": True,
        "hint": "الطن لازم يكون متعبّى شكاير تصدير، ومتسلّم شكاير، ومش متجهّز قبل كده، ومش متحمّل، وباتشه باتش الدفعة. طن متعبّى محلي مينفعش يتجهّز تصدير لحد ما تتغيّر جهته من بيانات الشكاير.",
    },
    "sacks_local": {
        "name": "تجهيز شكاير المحلي", "kind": "local", "sacks": True, "notice": False,
        "hint": "مفيش إخطار ومفيش PI — بتكتب رقم الطن بس، ونوع القفير والباتش وعدد الشكاير بيتقرأوا من سجل تعبئته. الطن لازم يكون متعبّى شكاير محلي ومتسلّم شكاير، ومش متجهّز قبل كده، ومش متحمّل. طن متعبّى تصدير مينفعش يتجهّز محلي لحد ما تتغيّر جهته من بيانات الشكاير.",
    },
}



def _prep_where(prep):
    """«إخطار تصدير 1042 · PI G115» — فين الطن ده اتجهّز."""
    return prep_service.prep_where(prep)



PREP_START_ROWS = 8

_TON_COLON = re.compile(r"^الطن\s+(\S+?):\s*(.*)$")
_TON_PLAIN = re.compile(r"^الطن\s+(\S+)")


def _sheet_rows_from_post(request, problems=()):
    """الشيت زي ما اتكتب، بقيم كل صف، وأخطاء كل طن على صفه."""
    numbers = request.POST.getlist("row_ton")
    codes = request.POST.getlist("row_code")
    sacks = request.POST.getlist("row_sacks")
    errors = {}
    for text in problems:
        text = (text or "").strip()
        match = _TON_COLON.match(text)
        if match:
            errors.setdefault(match.group(1).strip(), []).append(match.group(2).strip())
            continue
        match = _TON_PLAIN.match(text)
        if match:
            errors.setdefault(match.group(1).strip(), []).append(text)
    rows = []
    for index, ton in enumerate(numbers):
        rows.append({
            "index": index,
            "ton": (ton or "").strip(),
            "code": (codes[index] if index < len(codes) else "").strip(),
            "sacks": (sacks[index] if index < len(sacks) else "").strip(),
            "error": " · ".join(errors.get((ton or "").strip(), [])),
        })
    while len(rows) < PREP_START_ROWS:
        rows.append({"index": len(rows), "ton": "", "code": "", "sacks": "", "error": ""})
    return rows


def _prep_rows_from_post(request):
    """صفوف الشيت: رقم الطن، رقم C، وعدد الشكاير في أقسام الشكاير."""
    numbers = request.POST.getlist("row_ton")
    codes = request.POST.getlist("row_code")
    sacks = request.POST.getlist("row_sacks")
    rows = []
    for index, ton in enumerate(numbers):
        ton = (ton or "").strip()
        if not ton:
            continue
        rows.append({
            "ton": ton,
            "code": (codes[index] if index < len(codes) else "").strip(),
            "sacks": (sacks[index] if index < len(sacks) else "").strip(),
        })
    return rows



def _prep_ton_rows(bags):
    """بيانات الشيت: كل طن وحالته بالنسبة للتجهيز والتحميل."""
    rows = _ton_rows(bags)
    prepared = {
        prep.bag_id: prep
        for prep in Preparation.objects.filter(bag__in=bags).select_related("notification", "instalment")
    }
    loaded = set(LoadingLine.objects.filter(bag__in=bags).values_list("bag_id", flat=True))
    packing = {group.source_bag_id: group for group in SackGroup.objects.filter(source_bag__in=bags)}
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        row = rows.get(key)
        if row is None:
            continue
        prep = prepared.get(bag.pk)
        row["batch"] = bag.batch.code if bag.batch_id else ""
        pack = packing.get(bag.pk)
        row["pack_batch"] = (pack.packing_batch or "") if pack is not None else ""
        row["pack_sacks"] = str(pack.sacks_count or "") if pack is not None else ""
        row["pack_cls"] = (pack.classification or "") if pack is not None else ""
        row["pack_kg"] = trim_decimal(pack.weight_per_sack_kg) if pack is not None else ""
        row["side"] = packing_side.sacks_side(pack) if pack is not None else ""
        row["prepared"] = prep is not None
        row["prepared_where"] = _prep_where(prep)
        row["prepared_sacks"] = (
            Preparation.objects.filter(bag=bag).aggregate(total=Sum("sacks_count"))["total"] or 0
        )
        row["loaded"] = bag.pk in loaded
    return rows



def _prep_tons(preparations):
    """أطنان التجهيز: كل بجزة بوزنها (الطن الافتراضي ١٠٠٠ كجم)."""
    total = Decimal("0")
    for prep in preparations:
        total += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
    return total



def _prep_notice_json():
    """كل الإخطارات ودفعاتها للشيت: الرقم بيجيب العميل والدولة، والـ PI بيجيب الباتش والكميات."""
    data = {}
    for notification in SalesNotification.objects.prefetch_related("instalments"):
        preparations = list(
            Preparation.objects.filter(notification=notification).select_related("bag")
        )
        prepared_by_instalment = {}
        for prep in preparations:
            tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
            prepared_by_instalment[prep.instalment_id] = (
                prepared_by_instalment.get(prep.instalment_id, Decimal("0")) + tons
            )
        prepared_total = sum(prepared_by_instalment.values(), Decimal("0"))
        data[str(notification.number)] = {
            "kind": notification.kind,
            "kind_label": notification.kind_label,
            "customer": notification.customer_name,
            "country": notification.country,
            "notes": notification.notes,
            "total": trim_decimal(notification.total_quantity),
            "prepared": trim_decimal(prepared_total),
            "remaining": trim_decimal(
                max(Decimal("0"), notification.total_quantity - prepared_total)
            ),
            "instalments": [
                {
                    "pi": line.pi,
                    "batch": line.batch_no,
                    "quantity": trim_decimal(line.quantity),
                    "prepared": trim_decimal(prepared_by_instalment.get(line.pk, Decimal("0"))),
                    "remaining": trim_decimal(
                        max(
                            Decimal("0"),
                            line.quantity - prepared_by_instalment.get(line.pk, Decimal("0")),
                        )
                    ),
                }
                for line in notification.instalments.all()
            ],
        }
    return data



@login_required(login_url="dcp:login")
def preparation_entry(request):
    """التجهيز: تلات أقسام — بجزات التصدير، شكاير التصدير، شكاير المحلي."""
    counts = {key: Preparation.objects.filter(section=key).count() for key in PREP_SECTIONS}
    recent = list(
        Preparation.objects.select_related("bag", "created_by", "notification", "instalment")[:12]
    )
    for row in recent:
        row.tons = sacks_tons(row.sacks_count)
        row.focus_id = f"focus-prep-{row.pk}"
        row.where = _prep_where(row)
        row.section_label = _t(dict(PREPARATION_SECTIONS).get(row.section, "التجهيز"))
    return render(request, "dcp/preparation.html", {
        "shift": rotation.shift_at(timezone.now()),
        "sections": [
            {"key": key, "name": info["name"], "label": _t(info["name"]), "count": counts.get(key, 0)}
            for key, info in PREP_SECTIONS.items()
        ],
        "rows": recent,
    })



@login_required(login_url="dcp:login")
@transaction.atomic
def preparation_section(request, section):
    """قسم تجهيز: رقم الإخطار والـ PI فوق، والأرقام تحت في الشيت — كله دفعة واحدة."""
    section = (section or "").replace("-", "_")
    info = PREP_SECTIONS.get(section)
    if info is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:preparation")
    page = reverse("dcp:preparation_section", args=[section])

    bags = list(
        Bag.objects.select_related("report", "group", "cycle", "batch").order_by(
            "-cycle__number", "-report__date", "number"
        )
    )
    recent = list(
        Preparation.objects.filter(section=section)
        .select_related("bag", "created_by", "notification", "instalment")[:15]
    )
    for row in recent:
        row.tons = sacks_tons(row.sacks_count)
        row.where = _prep_where(row)
    def _page(sheet=None, form=None):
        """الصفحة كاملة. لو الحفظ اترفض، الشيت يرجع باللي اتكتب فيه."""
        if sheet is None:
            sheet = [
                {"index": i, "ton": "", "code": "", "sacks": "", "error": ""}
                for i in range(PREP_START_ROWS)
            ]
        return render(request, "dcp/preparation_sheet.html", {
        "section": section,
        "shift": rotation.shift_at(timezone.now()),
        "info": dict(info, label=_t(info["name"]), hint_label=_t(info["hint"])),
        "sections": [{"key": key, "name": value["name"]} for key, value in PREP_SECTIONS.items()],
        "ton_json": json_for_script(_prep_ton_rows(bags)),
        "notice_json": json_for_script(_prep_notice_json()),
        "rows": recent,
        "sheet_rows": sheet,
        "form": form or {"notice": "", "pi": ""},
        "blank_rows": [row["index"] for row in sheet],
        "can_delete": request.user.can("prep.delete", "edit"),
        })

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        wants_notice = info.get("notice", True)
        notice_no, pi, notification, instalment, problems = prep_service.resolve_notice(
            info, request.POST
        )

        rows = _prep_rows_from_post(request)
        if not rows:
            problems.append("مفيش أرقام في الشيت.")

        prepared_rows = []
        rows_ready = instalment is not None if wants_notice else True
        if rows_ready:
            prepared_rows, row_problems = prep_service.validate_rows(
                section, rows, instalment, notification
            )
            problems.extend(row_problems)

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            return _page(
                _sheet_rows_from_post(request, problems),
                {"notice": notice_no, "pi": pi},
            )

        prep_service.save_rows(section, prepared_rows, notification, instalment, request.user)
        what = prep_service.summary(prepared_rows, info)
        if notification is not None:
            messages.success(
                request,
                _t("اتجهّز {what} على {kind} {number}").format(
                    what=what, kind=notification.kind_label, number=notification.number,
                )
                + (f" · PI {instalment.pi}" if instalment is not None and instalment.pi else "") + ".",
            )
        else:
            batches = sorted({row["batch"] for row in prepared_rows if row["batch"]})
            messages.success(
                request,
                _t("اتجهّز {what} — {name}").format(what=what, name=info["name"])
                + (f" · {_t('باتش')} {' · '.join(batches)}" if batches else "") + ".",
            )
        return redirect(page)

    return _page()




@login_required(login_url="dcp:login")
@login_required(login_url="dcp:login")
def preparation_delete(request, pk):
    """حذف طن من التجهيز — رئيس القسم بس، ولسه ما اتحمّلش واتسلّمش.

    الحذف بيمس صف التجهيز بس: الطن وبالته وباتشه بيفضلوا زي ما هما، والطن
    بيرجع قابل للتجهيز وللتغيير من شاشة النوع.
    """
    if request.method != "POST":
        return redirect("dcp:preparation")
    prep = (
        Preparation.objects.select_related("bag", "notification", "instalment")
        .filter(pk=pk)
        .first()
    )
    if prep is None:
        messages.error(request, _t("صف التجهيز مش موجود."))
        return redirect("dcp:preparation")
    back = reverse("dcp:preparation_section", args=[prep.section.replace("_", "-")])
    if not request.user.can("prep.delete", "edit"):
        messages.error(request, _t("حذف طن من التجهيز لرئيس القسم بس."))
        return redirect(back)
    bag = prep.bag
    if LoadingLine.objects.filter(bag=bag).exists():
        messages.error(request, _t("الطن {a1}: متحمّل قبل كده — ما ينفعش يتشال من التجهيز.").format(a1=bag.number))
        return redirect(back)
    delivered = DeliveryLine.objects.filter(bag=bag).exists() or DeliveryLine.objects.filter(
        sack_group__source_bag=bag
    ).exists()
    if delivered:
        messages.error(request, _t("الطن {a1}: اتسلّم — ما ينفعش يتشال من التجهيز.").format(a1=bag.number))
        return redirect(back)
    where = _prep_where(prep)
    with transaction.atomic():
        prep.delete()
    messages.success(
        request,
        _t("الطن {a1} اتشال من التجهيز" + (f" ({where})" if where else "") + " — رجع قابل للتجهيز تاني.").format(a1=bag.number),
    )
    return redirect(back)


@login_required(login_url="dcp:login")
def preparation_waste(request):
    """هادر المخزن: كمية من المخزن بقت هادر، ومرتجعها للكنسة أو للإنتاج.

    الهادر بيفضل رصيد في المخزن باسمه (هادر شكاير / هادر بجزات)، ومش بيتجهّز
    ولا بيتحمّل تاني — بيتحرك بس بمرتجع.
    """
    page = reverse("dcp:preparation_waste")
    cards = [
        {"key": key, "label": _t(label), "kind": WarehouseWaste.CATEGORY_KINDS[key]}
        for key, label in WarehouseWaste.CATEGORIES
    ]

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        action = (request.POST.get("action") or "").strip()
        category = (request.POST.get("category") or "").strip()
        note = (request.POST.get("note") or "").strip()[:160]
        raw = (request.POST.get("quantity") or "").strip()
        problems = []

        if category not in WarehouseWaste.CATEGORY_KINDS:
            problems.append("اختار المربع.")
        try:
            quantity = Decimal(raw.replace("،", ".").replace(",", ".")) if raw else Decimal("0")
        except (InvalidOperation, ValueError):
            quantity = Decimal("0")
            problems.append("الكمية أرقام بس.")
        if quantity <= 0:
            problems.append("الكمية لازم تكون أكبر من صفر.")

        if action == "waste":
            if problems:
                messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
                return render(request, "dcp/preparation_waste.html", {
                    "cards": _waste_cards(cards), "shift": rotation.shift_at(timezone.now()),
                    "posted": request.POST,
                })
            report = _shift_report(timezone.now())[0]
            numbers = (request.POST.get("numbers") or "").strip()[:240]
            if category in ("sacks_local_raw", "sacks_export_raw", "bags_raw", "bags_export_prepared") and not numbers:
                problems.append("اكتب أرقام الطن/البالة اللي بقت هادر.")
                messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
                return render(request, "dcp/preparation_waste.html", {
                    "cards": _waste_cards(cards), "shift": rotation.shift_at(timezone.now()),
                    "posted": request.POST,
                })
            WarehouseWaste.objects.create(
                category=category,
                kind=WarehouseWaste.CATEGORY_KINDS[category],
                quantity=quantity,
                numbers=numbers,
                note=note,
                report=report,
                created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل هادر: {a1} طن — {a2}.").format(a1=trim_decimal(quantity), a2=_t(dict(WarehouseWaste.CATEGORIES)[category])),
            )
            return redirect(page)

        if action == "return":
            waste_id = (request.POST.get("waste") or "").strip()
            destination = (request.POST.get("destination") or "").strip()
            waste = WarehouseWaste.objects.filter(pk=waste_id).first() if waste_id.isdigit() else None
            if waste is None:
                problems.append("اختار الهادر اللي راجع.")
            if destination not in dict(WarehouseWasteReturn.DESTINATIONS):
                problems.append("اختار المرتجع يروح فين.")
            if waste is not None and quantity > waste.remaining:
                problems.append(
                    _t("المتبقي من الهادر {a1} طن بس.").format(a1=trim_decimal(waste.remaining))
                )
            if problems:
                messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
                return render(request, "dcp/preparation_waste.html", {
                    "cards": _waste_cards(cards), "shift": rotation.shift_at(timezone.now()),
                    "posted": request.POST,
                })
            report = _shift_report(timezone.now())[0]
            WarehouseWasteReturn.objects.create(
                waste=waste, destination=destination, quantity=quantity,
                note=note, report=report, created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل مرتجع {a1} طن — {a2}.").format(
                    a1=trim_decimal(quantity), a2=_t(dict(WarehouseWasteReturn.DESTINATIONS)[destination]),
                ),
            )
            return redirect(page)

        messages.error(request, _t("ما اتحفظش — مفيش حاجة مطلوبة."))
        return redirect(page)

    return render(request, "dcp/preparation_waste.html", {
        "cards": _waste_cards(cards),
        "shift": rotation.shift_at(timezone.now()),
        "posted": None,
    })


def _waste_cards(cards):
    """كل مربع ومعاه رصيده والمتبقي منه بعد المرتجعات."""
    for card in cards:
        rows = list(WarehouseWaste.objects.filter(category=card["key"]).order_by("-created_at"))
        total = sum((row.quantity or Decimal("0") for row in rows), Decimal("0"))
        returned = sum((row.returned_quantity for row in rows), Decimal("0"))
        card["rows"] = rows[:8]
        card["total"] = trim_decimal(total)
        card["returned"] = trim_decimal(returned)
        card["remaining"] = trim_decimal(total - returned)
        card["remaining_raw"] = total - returned
    return cards
