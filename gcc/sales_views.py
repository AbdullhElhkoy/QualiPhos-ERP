"""إخطارات المبيعات في GCC: تصدير ومحلي، بسطور أصناف ودفعات.

كل إخطار في مصنع واحد، والرقم مسلسل لكل نوع على حدة. الإشعارات
(إضافة/تعديل) بتوصل لكل مستخدمي المصنع وتتقفل لما يقفلها.
"""

from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _t

from gcc import models
from gcc.common import base_context, decimal_or_none, plant_or_404

HEADER_FIELDS = [
    "country", "purchase_request", "customer_name", "customer_code", "sales_order",
    "packing_code", "packing_desc", "sticker_url", "pallets", "container_cap",
    "sacks", "bags", "notes", "batch_no", "pro_date", "exp_date",
]

DIFF_LABELS = [
    ("اخطار رقم", "number"),
    ("التاريخ", "date"),
    ("الدولة", "country"),
    ("طلب شراء", "purchase_request"),
    ("اسم العميل", "customer_name"),
    ("كود العميل", "customer_code"),
    ("امر بيع", "sales_order"),
    ("كود التعبئة", "packing_code"),
    ("وصف كود التعبئة", "packing_desc"),
    ("الاستيكر", "sticker"),
    ("رابط الاستيكر", "sticker_url"),
    ("البالتات", "pallets"),
    ("سعة الحاوية", "container_cap"),
    ("الشكاير", "sacks"),
    ("الباجزات", "bags"),
    ("ملاحظات", "notes"),
    ("Batch No", "batch_no"),
    ("Pro Date", "pro_date"),
    ("Exp Date", "exp_date"),
]

INSTALMENT_FIELDS = [
    ("pi", "inst_pi"), ("batch_no", "inst_batch"), ("quantity", "inst_qty"),
    ("bags", "inst_bags"), ("sacks", "inst_sacks"), ("pallets", "inst_pallets"),
    ("container_cap", "inst_container"), ("pro_date", "inst_pro"),
    ("exp_date", "inst_exp"), ("note", "inst_note"),
]

BLANK_ROWS = 3


def _can_write(user, plant=None):
    """إخطارات المصنع: صلاحية الشاشة من جدول الصلاحيات."""
    if not getattr(user, "is_authenticated", False):
        return False
    if plant is None:
        return bool(user.is_superuser or user.can_manage or user.can_enter_notices)
    return user.can(f"gcc.{plant.code.upper()}.sales", "edit")


def _guard(request):
    if _can_write(request.user, getattr(request, "gcc_plant", None)):
        return None
    messages.error(request, _t("إخطارات المبيعات محتاجة صلاحية «إدخال وتعديل الإخطارات»."))
    return redirect("gcc:home", plant_code=request.gcc_plant.code)


def _next_number(kind):
    """أول رقم فاضي في النوع ده جوه المصنع."""
    top = models.SalesNotice.objects.filter(kind=kind).order_by("-number").first()
    return (top.number + 1) if top else 1


def _form_values(request, kind, notice=None):
    """قيم الفورم: من البوست لو فيه، وإلا من الإخطار، وإلا فاضية."""
    source = request.POST if request.method == "POST" else None
    values = {}
    for field in HEADER_FIELDS:
        if source is not None:
            values[field] = (source.get(field) or "").strip()
        elif notice is not None:
            values[field] = getattr(notice, field, "") or ""
        else:
            values[field] = ""
    if source is not None:
        values["number"] = (source.get("number") or "").strip()
        values["date"] = (source.get("date") or "").strip()
        values["sticker"] = (source.get("sticker") or "").strip().lower() in ("1", "true", "on", "yes")
    elif notice is not None:
        values["number"] = str(notice.number)
        values["date"] = notice.date.strftime("%Y-%m-%d") if notice.date else ""
        values["sticker"] = bool(notice.sticker)
    else:
        values["number"] = str(_next_number(kind))
        values["date"] = timezone.localdate().strftime("%Y-%m-%d")
        values["sticker"] = False
    if not values["date"]:
        values["date"] = timezone.localdate().strftime("%Y-%m-%d")

    rows = []
    if source is not None:
        codes = source.getlist("item_code")
        quantities = source.getlist("item_qty")
        units = source.getlist("item_unit")
        notes = source.getlist("item_note")
        for index in range(len(quantities)):
            rows.append({
                "code": codes[index] if index < len(codes) else "",
                "quantity": quantities[index] if index < len(quantities) else "",
                "unit": units[index] if index < len(units) else "TO",
                "note": notes[index] if index < len(notes) else "",
            })
    elif notice is not None:
        for line in notice.items.all():
            rows.append({
                "code": line.code,
                "quantity": models.trim_decimal(line.quantity),
                "unit": line.unit,
                "note": line.note,
            })
    while len(rows) < BLANK_ROWS:
        rows.append({"code": "", "quantity": "", "unit": "TO", "note": ""})
    values["items"] = rows

    instalments = []
    if source is not None:
        columns = {field: source.getlist(name) for field, name in INSTALMENT_FIELDS}
        count = max((len(values_) for values_ in columns.values()), default=0)
        for index in range(count):
            instalments.append({
                field: (columns[field][index] if index < len(columns[field]) else "").strip()
                for field, _name in INSTALMENT_FIELDS
            })
    elif notice is not None:
        for line in notice.instalments.all():
            instalments.append({
                "pi": line.pi, "batch_no": line.batch_no,
                "quantity": models.trim_decimal(line.quantity) if line.quantity else "",
                "bags": line.bags, "sacks": line.sacks, "pallets": line.pallets,
                "container_cap": line.container_cap, "pro_date": line.pro_date,
                "exp_date": line.exp_date, "note": line.note,
            })
    while len(instalments) < BLANK_ROWS:
        instalments.append({field: "" for field, _name in INSTALMENT_FIELDS})
    values["instalments"] = instalments
    return values


def _items_from_post(request):
    codes = request.POST.getlist("item_code")
    quantities = request.POST.getlist("item_qty")
    units = request.POST.getlist("item_unit")
    notes = request.POST.getlist("item_note")
    rows = []
    for index in range(len(quantities)):
        quantity = decimal_or_none(quantities[index] if index < len(quantities) else "")
        if quantity is None or quantity <= 0:
            continue
        unit = (units[index] if index < len(units) else "TO") or "TO"
        if unit not in dict(models.SALES_UNITS):
            unit = "TO"
        rows.append({
            "code": (codes[index] if index < len(codes) else "").strip()[:30],
            "quantity": quantity,
            "unit": unit,
            "note": (notes[index] if index < len(notes) else "").strip()[:160],
            "position": len(rows),
        })
    return rows


def _instalments_from_post(request):
    columns = {field: request.POST.getlist(name) for field, name in INSTALMENT_FIELDS}
    count = max((len(values) for values in columns.values()), default=0)
    rows = []
    for index in range(count):
        raw = {field: (columns[field][index] if index < len(columns[field]) else "").strip()
               for field, _name in INSTALMENT_FIELDS}
        if not any(raw.values()):
            continue
        rows.append({
            "pi": raw["pi"][:40],
            "batch_no": raw["batch_no"][:40],
            "quantity": decimal_or_none(raw["quantity"]) or Decimal("0"),
            "bags": raw["bags"][:60],
            "sacks": raw["sacks"][:60],
            "pallets": raw["pallets"] if raw["pallets"] in dict(models.SALES_PALLETS) else "",
            "container_cap": raw["container_cap"][:30],
            "pro_date": raw["pro_date"][:20],
            "exp_date": raw["exp_date"][:20],
            "note": raw["note"][:160],
            "position": len(rows),
        })
    return rows


def _snapshot(notice):
    """صورة من قيم الإخطار — بتتقارن قبل وبعد عشان نعرف اللي اتغير."""
    snap = {}
    for label, field in DIFF_LABELS:
        value = getattr(notice, field)
        if field == "sticker":
            value = "يوجد" if value else "لا يوجد"
        elif field == "pallets":
            value = models.SALES_PALLET_LABELS.get(value, value or "")
        elif field == "date":
            value = value.strftime("%Y-%m-%d") if value else ""
        else:
            value = value or ""
        snap[label] = str(value).strip()
    snap["الدفعات"] = " · ".join(
        f"PI {line.pi or '—'} · {line.batch_no or '—'} · {line.quantity_label} طن"
        for line in notice.instalments.all()
    )
    snap["الكمية"] = notice.quantity_label
    snap["الأصناف"] = " · ".join(
        f"{line.code or '—'} {line.name} {models.SALES_UNIT_LABELS.get(line.unit, line.unit)} {line.note}".strip()
        for line in notice.items.all()
    )
    return snap


def _diff(before, after):
    """«التاريخ: 2026-12-01 ← 2026-12-05 · اسم العميل: ...» للسطور اللي اتغيرت."""
    parts = []
    for label in before:
        if before[label] != after.get(label):
            parts.append(f"{label}: {before[label] or '—'} ← {after.get(label) or '—'}")
    return " · ".join(parts)[:400]


def _apply(request, kind, notice=None):
    """حفظ الإخطار من البوست. بيرجع (الإخطار، قايمة أخطاء)."""
    values = _form_values(request, kind, notice)
    errors = []

    number = decimal_or_none(values["number"])
    if number is None or number < 1 or number != int(number):
        errors.append(_t("اخطار رقم لازم يكون رقم صحيح."))
        number = None
    elif models.SalesNotice.objects.filter(kind=kind, number=int(number)).exclude(
        pk=notice.pk if notice else None
    ).exists():
        errors.append(_t("اخطار رقم {n} متسجل قبل كده في نفس النوع.").format(n=int(number)))

    parsed_date = None
    if values["date"]:
        try:
            parsed_date = date.fromisoformat(values["date"])
        except ValueError:
            parsed_date = None
    if parsed_date is None:
        errors.append(_t("التاريخ مطلوب."))
        parsed_date = timezone.localdate()

    if not values["customer_name"]:
        errors.append(_t("اسم العميل مطلوب."))

    items = _items_from_post(request)
    if not items:
        errors.append(_t("لازم سطر صنف واحد على الأقل بكمية."))

    instalments = _instalments_from_post(request)
    if not instalments:
        errors.append(_t("لازم دفعة واحدة على الأقل: PI وباتش وكمية."))
    elif len(instalments) > 10:
        errors.append(_t("الحد الأقصى 10 دفعات في الإخطار الواحد."))
    else:
        for row_number, row in enumerate(instalments, start=1):
            if kind == models.SalesNotice.KIND_EXPORT and not row["pi"]:
                errors.append(_t("الدفعة {n}: PI مطلوب.").format(n=row_number))
            if not row["batch_no"]:
                errors.append(_t("الدفعة {n}: الباتش مطلوب.").format(n=row_number))
            if row["quantity"] <= 0:
                errors.append(_t("الدفعة {n}: الكمية مطلوبة.").format(n=row_number))
        seen_pi = set()
        for row in instalments:
            key = (row["pi"] or "").strip().lower()
            if not key:
                continue
            if key in seen_pi:
                errors.append(_t("PI {pi} متكرر في نفس الإخطار.").format(pi=row["pi"]))
            seen_pi.add(key)

    if values["sticker"] and not values["sticker_url"]:
        errors.append(_t("اخترت «يوجد» استيكر — حط رابط الاستيكر."))

    if errors:
        return None, errors

    target = notice or models.SalesNotice(kind=kind, created_by=request.user)
    target.kind = kind
    target.number = int(number)
    target.date = parsed_date
    for field in HEADER_FIELDS:
        setattr(target, field, values[field])
    target.pallets = values["pallets"] if values["pallets"] in dict(models.SALES_PALLETS) else ""
    target.sticker = bool(values["sticker"])
    if not target.sticker:
        target.sticker_url = ""
    if kind == models.SalesNotice.KIND_LOCAL:
        target.country = ""
        target.container_cap = ""
    with transaction.atomic():
        target.save()
        target.items.all().delete()
        for row in items:
            models.SalesNoticeItem.objects.create(
                notice=target, code=row["code"], name=target.plant.name_ar,
                quantity=row["quantity"], unit=row["unit"], note=row["note"],
                position=row["position"],
            )
        target.instalments.all().delete()
        for row in instalments:
            models.SalesInstalment.objects.create(notice=target, **row)

        # راس الإخطار بياخد قيم أول دفعة — أي شاشة بتقرا من الراس تفضل شغالة.
        first = target.instalments.first()
        if first is not None:
            target.pi = first.pi
            target.batch_no = first.batch_no
            target.pallets = first.pallets
            target.container_cap = first.container_cap
            target.sacks = first.sacks
            target.bags = first.bags
            target.pro_date = first.pro_date
            target.exp_date = first.exp_date
            target.save(update_fields=["pi", "batch_no", "pallets", "container_cap", "sacks",
                                       "bags", "pro_date", "exp_date"])
        if kind == models.SalesNotice.KIND_LOCAL:
            target.pi = ""

        counter = models.Sequence.load(
            models.Sequence.KIND_ORDER_EXPORT if kind == models.SalesNotice.KIND_EXPORT
            else models.Sequence.KIND_ORDER_LOCAL
        )
        if target.number >= counter.current:
            counter.current = target.number + 1
            counter.save(update_fields=["current", "updated_at"])
    return target, []


def _log_change(notice, user, kind, changes=""):
    """إشعار لكل مستخدمي المصنع: إضافة أو تعديل، وكل تفاصيله."""
    summary = " · ".join(
        f"{line.name} — {models.trim_decimal(line.quantity)} "
        f"{models.SALES_UNIT_LABELS.get(line.unit, line.unit)}"
        for line in notice.items.all()
    )
    models.SalesChange.objects.create(
        notice=notice,
        kind=kind,
        title=f"{notice.kind_label} رقم {notice.number}",
        customer=notice.customer_name,
        item_summary=summary[:160],
        change_summary=(changes or "")[:400],
        actor=user if getattr(user, "is_authenticated", False) else None,
        created_at=timezone.now(),
    )


def _unseen(user):
    seen = models.SalesChangeSeen.objects.filter(user=user).values_list("change_id", flat=True)
    return list(models.SalesChange.objects.exclude(pk__in=seen)[:20])


@login_required(login_url="dcp:login")
def sales_home(request, plant_code):
    """الإخطارات: بلاطات التصدير والمحلي، والإشعارات الجديدة فوق."""
    plant = plant_or_404(request)
    blocked = _guard(request)
    if blocked:
        return blocked
    ctx = base_context(request, plant)
    ctx["export_count"] = models.SalesNotice.objects.filter(
        kind=models.SalesNotice.KIND_EXPORT).count()
    ctx["local_count"] = models.SalesNotice.objects.filter(
        kind=models.SalesNotice.KIND_LOCAL).count()
    ctx["changes"] = _unseen(request.user)
    ctx["can_write"] = True
    return render(request, "gcc/sales_home.html", ctx)


@login_required(login_url="dcp:login")
def sales_list(request, plant_code, kind):
    plant = plant_or_404(request)
    if kind not in dict(models.SalesNotice.KIND_CHOICES):
        return redirect("gcc:sales_home", plant_code=plant.code)
    ctx = base_context(request, plant)
    ctx["kind"] = kind
    ctx["kind_label"] = dict(models.SalesNotice.KIND_CHOICES)[kind]
    ctx["rows"] = list(
        models.SalesNotice.objects.filter(kind=kind).prefetch_related("items", "instalments")
    )
    ctx["can_write"] = _can_write(request.user)
    return render(request, "gcc/sales_list.html", ctx)


@login_required(login_url="dcp:login")
def sales_new(request, plant_code, kind):
    plant = plant_or_404(request)
    blocked = _guard(request)
    if blocked:
        return blocked
    if kind not in dict(models.SalesNotice.KIND_CHOICES):
        return redirect("gcc:sales_home", plant_code=plant.code)

    if request.method == "POST":
        target, errors = _apply(request, kind)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            _log_change(target, request.user, models.SalesChange.KIND_ADD)
            messages.success(request, _t("اتسجل {a1} رقم {a2}.").format(
                a1=target.kind_label, a2=target.number))
            return redirect("gcc:sales_list", plant_code=plant.code, kind=kind)

    ctx = base_context(request, plant)
    ctx.update({
        "kind": kind,
        "kind_label": dict(models.SalesNotice.KIND_CHOICES)[kind],
        "form": _form_values(request, kind),
        "units": models.SALES_UNITS,
        "pallets": models.SALES_PALLETS,
        "is_edit": False,
    })
    return render(request, "gcc/sales_form.html", ctx)


@login_required(login_url="dcp:login")
def sales_edit(request, plant_code, pk):
    plant = plant_or_404(request)
    blocked = _guard(request)
    if blocked:
        return blocked
    notice = get_object_or_404(models.SalesNotice, pk=pk)
    kind = notice.kind

    if request.method == "POST":
        before = _snapshot(notice)
        target, errors = _apply(request, kind, notice)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            changes = _diff(before, _snapshot(target))
            if changes:
                _log_change(target, request.user, models.SalesChange.KIND_EDIT, changes)
            messages.success(request, _t("اتعدّل {a1} رقم {a2}.").format(
                a1=target.kind_label, a2=target.number))
            return redirect("gcc:sales_view", plant_code=plant.code, pk=target.pk)

    ctx = base_context(request, plant)
    ctx.update({
        "kind": kind,
        "kind_label": dict(models.SalesNotice.KIND_CHOICES)[kind],
        "form": _form_values(request, kind, notice),
        "units": models.SALES_UNITS,
        "pallets": models.SALES_PALLETS,
        "is_edit": True,
        "notice": notice,
    })
    return render(request, "gcc/sales_form.html", ctx)


@login_required(login_url="dcp:login")
def sales_view(request, plant_code, pk):
    plant = plant_or_404(request)
    notice = get_object_or_404(models.SalesNotice, pk=pk)
    ctx = base_context(request, plant)
    ctx.update({
        "notice": notice,
        "items": list(notice.items.all()),
        "instalments": list(notice.instalments.all()),
        "can_write": _can_write(request.user),
        "unit_labels": models.SALES_UNIT_LABELS,
    })
    return render(request, "gcc/sales_view.html", ctx)


@login_required(login_url="dcp:login")
def sales_print(request, plant_code, pk):
    plant = plant_or_404(request)
    notice = get_object_or_404(models.SalesNotice, pk=pk)
    ctx = base_context(request, plant)
    ctx.update({
        "notice": notice,
        "items": list(notice.items.all()),
        "instalments": list(notice.instalments.all()),
        "unit_labels": models.SALES_UNIT_LABELS,
    })
    return render(request, "gcc/sales_print.html", ctx)


@login_required(login_url="dcp:login")
def sales_changes_seen(request, plant_code):
    plant = plant_or_404(request)
    if request.method == "POST":
        for change in _unseen(request.user):
            models.SalesChangeSeen.objects.get_or_create(change=change, user=request.user)
    return redirect("gcc:sales_home", plant_code=plant.code)
