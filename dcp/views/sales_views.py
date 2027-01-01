"""sales_views: moved verbatim out of dcp/views.py."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils.translation import gettext as _t
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from dcp.models import LoadingLine, Preparation, SALES_KINDS, SALES_ITEM_CODE, SALES_ITEM_NAME, SALES_PALLETS, SALES_SECTOR, SALES_UNIT_LABELS, SALES_UNITS, SalesNotice, SalesNoticeSeen, SalesInstalment, SalesNotification, SalesNotificationItem, trim_decimal
from .returns_views import CUSTOMER_RETURN_EDIT_ROLES


@login_required(login_url="dcp:login")
def sales_orders(request):
    """إخطارات المبيعات: الصفحة جاهزة، والتفاصيل هتتضاف لما يقول."""
    if not (request.user.can("sales.export", "view") or request.user.can("sales.local", "view")):
        messages.error(request, _t("إخطارات المبيعات لرئيس القسم والمدير."))
        return redirect("dcp:home")
    return render(request, "dcp/sales_orders.html", {})



SALES_DIFF_FIELDS = [
    ("اخطار رقم", "number"),
    ("التاريخ", "date"),
    ("القطاع", "sector"),
    ("الدولة", "country"),
    ("PI", "pi"),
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
    ("الشكائر", "sacks"),
    ("الباجزات", "bags"),
    ("ملاحظات", "notes"),
    ("Batch No", "batch_no"),
    ("Pro Date", "pro_date"),
    ("Exp Date", "exp_date"),
]



SALES_FORM_FIELDS = [
    "number", "date", "country", "pi", "purchase_request", "customer_name",
    "customer_code", "sales_order", "packing_code", "packing_desc", "sticker_url",
    "pallets", "container_cap", "sacks", "bags", "notes", "batch_no", "pro_date",
    "exp_date",
]



def _sales_guard(request):
    """إخطارات المبيعات لرئيس القسم والمدير — زي ما كانت."""
    user = request.user
    if user.can("sales.export", "view") or user.can("sales.local", "view"):
        return None
    messages.error(request, _t("إخطارات المبيعات محتاجة صلاحية «إدخال وتعديل الإخطارات»."))
    return redirect("dcp:home")



def _dec_or_none(text):
    text = (text or "").strip().replace("٫", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, TypeError):
        return None



def _sales_items_from_post(request):
    """سطور الأصناف اللي فيها كمية — السطور الفاضية بتتشال."""
    codes = request.POST.getlist("item_code")
    quantities = request.POST.getlist("item_qty")
    notes = request.POST.getlist("item_note")
    rows = []
    for index in range(len(quantities)):
        quantity = _dec_or_none(quantities[index] if index < len(quantities) else "")
        if quantity is None or quantity <= 0:
            continue
        unit = "TO"
        rows.append({
            "code": (codes[index] if index < len(codes) else "").strip(),
            "quantity": quantity,
            "unit": unit,
            "note": (notes[index] if index < len(notes) else "").strip(),
            "position": len(rows),
        })
    return rows



INSTALMENT_FIELDS = [
    ("pi", "inst_pi"), ("batch_no", "inst_batch"), ("quantity", "inst_qty"),
    ("bags", "inst_bags"), ("sacks", "inst_sacks"), ("pallets", "inst_pallets"),
    ("container_cap", "inst_container"), ("pro_date", "inst_pro"),
    ("exp_date", "inst_exp"), ("note", "inst_note"),
]



def _sales_instalments_from_post(request):
    """سطور الدفعات (PI) اللي فيها كمية أو PI — السطور الفاضية بتتشال."""
    columns = {}
    for field, name in INSTALMENT_FIELDS:
        columns[field] = request.POST.getlist(name)
    count = max((len(values) for values in columns.values()), default=0)
    rows = []
    for index in range(count):
        row = {}
        for field, _name in INSTALMENT_FIELDS:
            values = columns[field]
            row[field] = (values[index] if index < len(values) else "").strip()
        quantity = _dec_or_none(row["quantity"])
        if quantity is None or quantity <= 0:
            if not row["pi"] and not row["batch_no"]:
                continue
            quantity = Decimal("0")
        row["quantity"] = quantity
        if row["pallets"] not in dict(SALES_PALLETS):
            row["pallets"] = ""
        row["position"] = len(rows)
        rows.append(row)
    return rows



def _sales_form_values(request, kind, notification=None):
    """قيم الفورم: من البوست لو فيه خطأ، وإلا من الإخطار، وإلا فاضية."""
    source = request.POST if request.method == "POST" else None
    values = {}
    for field in SALES_FORM_FIELDS:
        if source is not None:
            values[field] = (source.get(field) or "").strip()
        elif notification is not None:
            raw = getattr(notification, field, "")
            values[field] = raw.strftime("%Y-%m-%d") if field == "date" and raw else (raw or "")
        else:
            values[field] = ""
    if source is not None:
        # القيمة جاية من <select> نص: "0" معناها «لا يوجد»، مش قيمة صح.
        values["sticker"] = (source.get("sticker") or "").strip().lower() in ("1", "true", "on", "yes")
    elif notification is not None:
        values["sticker"] = bool(notification.sticker)
    else:
        values["sticker"] = False
    if not values.get("date"):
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
    elif notification is not None:
        for line in notification.items.all():
            rows.append({
                "code": line.code,
                "quantity": trim_decimal(line.quantity),
                "unit": line.unit,
                "note": line.note,
            })
    if not rows:
        rows = [{"code": SALES_ITEM_CODE, "quantity": "", "unit": "TO", "note": ""}]
    while len(rows) < 3:
        rows.append({"code": "", "quantity": "", "unit": "TO", "note": ""})
    values["items"] = rows

    instalments = []
    if source is not None:
        columns = {field: source.getlist(name) for field, name in INSTALMENT_FIELDS}
        count = max((len(v) for v in columns.values()), default=0)
        for index in range(count):
            row = {}
            for field, _name in INSTALMENT_FIELDS:
                v = columns[field]
                row[field] = (v[index] if index < len(v) else "").strip()
            instalments.append(row)
    elif notification is not None:
        for line in notification.instalments.all():
            instalments.append({
                "pi": line.pi, "batch_no": line.batch_no,
                "quantity": trim_decimal(line.quantity) if line.quantity else "",
                "bags": line.bags, "sacks": line.sacks, "pallets": line.pallets,
                "container_cap": line.container_cap, "pro_date": line.pro_date,
                "exp_date": line.exp_date, "note": line.note,
            })
    while len(instalments) < 3:
        instalments.append({field: "" for field, _name in INSTALMENT_FIELDS})
    values["instalments"] = instalments
    return values



def _sales_snapshot(notification):
    """صورة من قيم الإخطار — بتتقارن قبل وبعد عشان نعرف اللي اتغير."""
    snap = {}
    for label, field in SALES_DIFF_FIELDS:
        value = getattr(notification, field)
        if field == "sticker":
            value = "يوجد" if value else "لا يوجد"
        elif field == "pallets":
            value = dict(SALES_PALLETS).get(value, value or "")
        elif field == "date":
            value = value.strftime("%Y-%m-%d") if value else ""
        else:
            value = value or ""
        snap[label] = str(value).strip()
    snap["الدفعات"] = " · ".join(
        f"PI {line.pi or '—'} · {line.batch_no or '—'} · {line.quantity_label} طن"
        for line in notification.instalments.all()
    )
    snap["الكمية"] = notification.quantity_label
    snap["الأصناف"] = " · ".join(
        f"{line.code or '—'} {line.name} {SALES_UNIT_LABELS.get(line.unit, line.unit)} {line.note}".strip()
        for line in notification.items.all()
    )
    return snap



# أطوال الحقول النصية من الموديل نفسه. PostgreSQL بيرفض الأطول بـ500 (sqlite بيعديها)،
# فبنتحقق قبل الحفظ وبنقول للمستخدم الحقل وطوله.
def _field_limit(model, field):
    return model._meta.get_field(field).max_length


def _length_errors(values, model=SalesNotification):
    errors = []
    for field in SALES_FORM_FIELDS:
        limit = _field_limit(model, field)
        if not limit:
            continue
        value = (values.get(field) or "").strip()
        if len(value) > limit:
            label = model._meta.get_field(field).verbose_name
            errors.append(f"{label} أطول من {limit} حرف — قصّره.")
    return errors


def _sales_next_local_number():
    """رقم الإخطار المحلي بيتحدد لوحده: أكبر رقم مسجّل + 1."""
    last = (
        SalesNotification.objects.filter(kind="local")
        .order_by("-number")
        .values_list("number", flat=True)
        .first()
    )
    return (last or 0) + 1


def _sales_apply(request, kind, notification=None):
    """حفظ الإخطار من البوست. بيرجع (الإخطار، قايمة أخطاء)."""
    values = _sales_form_values(request, kind, notification)
    errors = []
    # الإخطار المحلي بيتسجل بالاسم بس: الرقم والتاريخ بيتحددوا لوحدهم، ومفيش أصناف ولا دفعات.
    local = kind == "local"

    if local:
        number = notification.number if notification is not None else _sales_next_local_number()
        parsed_date = notification.date if notification is not None else timezone.localdate()
    else:
        number = _dec_or_none(values["number"])
        if number is None or number < 1 or number != int(number):
            errors.append("اخطار رقم لازم يكون رقم صحيح.")
            number = None
        elif SalesNotification.objects.filter(kind=kind, number=int(number)).exclude(
            pk=notification.pk if notification else None
        ).exists():
            errors.append(f"اخطار رقم {int(number)} متسجل قبل كده في نفس النوع.")

        parsed_date = None
        if values["date"]:
            try:
                parsed_date = date.fromisoformat(values["date"])
            except ValueError:
                parsed_date = None
        if parsed_date is None:
            errors.append("التاريخ مطلوب.")
            parsed_date = timezone.localdate()

    if not values["customer_name"]:
        errors.append("اسم العميل مطلوب.")

    errors.extend(_length_errors(values))


    # الإخطار المحلي صنفه ثابت: منتج مصنع DCP، سطر واحد من غير كمية.
    items = (
        [{"code": SALES_ITEM_CODE, "quantity": "0", "unit": "TO", "note": "", "position": 0}]
        if local
        else _sales_items_from_post(request)
    )
    if not local and not items:
        errors.append("لازم سطر صنف واحد على الأقل بكمية.")

    instalments = [] if local else _sales_instalments_from_post(request)
    if local:
        pass
    elif not instalments:
        errors.append("لازم دفعة واحدة على الأقل: PI وباتش وكمية.")
    elif len(instalments) > 10:
        errors.append("الحد الأقصى 10 دفعات في الإخطار الواحد.")
    else:
        for number_row, row in enumerate(instalments, start=1):
            if kind == "export" and not row["pi"]:
                errors.append(f"الدفعة {number_row}: PI مطلوب.")
            if not row["batch_no"]:
                errors.append(f"الدفعة {number_row}: الباتش مطلوب.")
            elif len(row["batch_no"].strip()) > _field_limit(SalesInstalment, "batch_no"):
                errors.append(
                    f"الدفعة {number_row}: الباتش أطول من "
                    f"{_field_limit(SalesInstalment, 'batch_no')} حرف — قصّره."
                )
            if row["quantity"] <= 0:
                errors.append(f"الدفعة {number_row}: الكمية مطلوبة.")
        seen_pi = set()
        for row in instalments:
            key = (row["pi"] or "").strip().lower()
            if not key:
                continue
            if key in seen_pi:
                errors.append(f"PI {row['pi']} متكرر في نفس الإخطار.")
            seen_pi.add(key)

    if values["sticker"] and not values["sticker_url"]:
        errors.append("اخترت «يوجد» استيكر — حط رابط الاستيكر.")

    if errors:
        return None, errors

    target = notification or SalesNotification(kind=kind, created_by=request.user)
    target.kind = kind
    target.number = int(number)
    target.date = parsed_date
    target.sector = values["sector"] if "sector" in values else SALES_SECTOR
    for field in SALES_FORM_FIELDS:
        if field in ("number", "date"):
            continue
        if field == "pallets":
            setattr(target, field, values[field] if values[field] in dict(SALES_PALLETS) else "")
        else:
            setattr(target, field, values[field])
    target.sticker = bool(values["sticker"])
    if not target.sticker:
        target.sticker_url = ""
    if kind == "local":
        target.country = ""
        target.pi = ""
        target.container_cap = ""
    if notification is None:
        target.created_by = request.user
    target.save()

    # الإخطار المحلي مالوش دفعات ولا أصناف — بنسيب اللي موجود زي ما هو.
    if not local:
        # الدفعات بتتحدّث في مكانها لو الـ PI زي ما هو، عشان تجهيز البجزات يفضل مربوظ
        # بالدفعة. اللي بيتشال هو اللي الـ PI بتاعه مش موجود في الفورم.
        existing = {}
        if notification is not None:
            for line in notification.instalments.all():
                existing[(line.pi or "").strip().lower()] = line
        keep = set()
        for row in instalments:
            key = (row["pi"] or "").strip().lower()
            line = existing.get(key)
            if line is None:
                SalesInstalment.objects.create(notification=target, **row)
                continue
            for field, value in row.items():
                setattr(line, field, value)
            line.save()
            keep.add(line.pk)
        if notification is not None:
            notification.instalments.exclude(pk__in=keep).delete()

        # راس الإخطار بياخد قيم أول دفعة — أي شاشة قديمة بتقرا من الراس تفضل شغالة.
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

        target.items.all().delete()
        for row in items:
            SalesNotificationItem.objects.create(
                notification=target,
                code=row["code"],
                name=SALES_ITEM_NAME,
                quantity=row["quantity"],
                unit=row["unit"],
                note=row["note"],
                position=row["position"],
            )
    if local:
        # الصنف الثابت بيتكتب على الإخطار المحلي عشان يفضل معروف في الطباعة والعرض.
        target.items.all().delete()
        for row in items:
            SalesNotificationItem.objects.create(
                notification=target,
                code=row["code"],
                name=SALES_ITEM_NAME,
                quantity=row["quantity"],
                unit=row["unit"],
                note=row["note"],
                position=row["position"],
            )
    return target, []



SALES_EDIT_ROLES = CUSTOMER_RETURN_EDIT_ROLES



def _sales_edit_perm(user):
    """إدخال الإخطارات وتعديلها: صلاحية التعديل على شاشة الإخطارات."""
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(user.can("sales.export", "edit") or user.can("sales.local", "edit"))



def _notice_has_loading(notification):
    """الإخطار اللي اتحمّل عليه ما يتعدلش: أي بجزة متجهّزة على دفعاته اتحمّلت، أو قائمة تحميل عليه."""
    bags = Preparation.objects.filter(instalment__notification=notification).values_list(
        "bag_id", flat=True
    )
    return bool(bags) and LoadingLine.objects.filter(bag_id__in=list(bags)).exists()



def _prep_tons_on(instalment):
    """أطنان البجزات المتجهّزة على دفعة، وعددها."""
    preps = list(Preparation.objects.filter(instalment=instalment).select_related("bag"))
    tons = sum((Decimal(prep.bag.weight_kg or 1000) / Decimal("1000") for prep in preps), Decimal("0"))
    return tons, preps



def _sales_transfer_needs(notification, posted_rows):
    """التلات حالات اللي محتاجة تحويل: حذف دفعة، تغيير باتشها، أو تقليل كميتها عن المتجهّز.

    بيرجّع قايمة بالدفعات المتأثرة واللي عليها تجهيز. لو مفيش تجهيز، مفيش تحويل —
    الجزء ده بيتشال عادي.
    """
    posted = {(row["pi"] or "").strip().lower(): row for row in posted_rows}
    needs = []
    for line in notification.instalments.all():
        key = (line.pi or "").strip().lower()
        prepared_tons, preps = _prep_tons_on(line)
        if prepared_tons <= 0:
            continue
        row = posted.get(key)
        reason = ""
        if row is None:
            reason = "removed"
        elif (row["batch_no"] or "").strip() != (line.batch_no or "").strip():
            reason = "batch"
        elif row["quantity"] < prepared_tons:
            reason = "quantity"
        if not reason:
            continue
        needs.append({
            "key": key,
            "pi": line.pi,
            "batch": line.batch_no,
            "prepared": trim_decimal(prepared_tons),
            "count": len(preps),
            "prep_ids": [prep.pk for prep in preps],
            "reason": reason,
            "move_tons": trim_decimal(
                prepared_tons if reason != "quantity" else prepared_tons - row["quantity"]
            ),
        })
    return needs



def _sales_move_prepared_ids(prep_ids, target_instalment, tons_to_move):
    """بينقل تجهيزات محددة (بالأقدم) لدفعة تانية في إخطار تاني."""
    moved = Decimal("0")
    count = 0
    preps = Preparation.objects.filter(pk__in=prep_ids).select_related("bag").order_by("prepared_at")
    for prep in preps:
        if moved >= tons_to_move:
            break
        prep.instalment = target_instalment
        prep.notification = target_instalment.notification
        prep.save(update_fields=["instalment", "notification"])
        moved += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        count += 1
    return moved, count



def _sales_move_prepared(instalment, target_instalment, tons_to_move):
    """بينقل البجزات المتجهّزة على دفعة لدفعة تانية في إخطار تاني — الأقدم الأول."""
    moved = Decimal("0")
    count = 0
    for prep in Preparation.objects.filter(instalment=instalment).select_related("bag").order_by("prepared_at"):
        if moved >= tons_to_move:
            break
        prep.instalment = target_instalment
        prep.notification = target_instalment.notification
        prep.save(update_fields=["instalment", "notification"])
        moved += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        count += 1
    return moved, count



@login_required(login_url="dcp:login")
def sales_notice_open(request):
    """«تعديل إخطار»: بيفتح الإخطار برقمه ونوعه على فورم التعديل."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    if not _sales_edit_perm(request.user):
        messages.error(request, _t("تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات»."))
        return redirect("dcp:sales_home")
    kind = (request.POST.get("kind") or "").strip()
    number = (request.POST.get("number") or "").strip()
    if kind not in dict(SALES_KINDS) or not number.isdigit():
        messages.error(request, _t("اختار النوع واكتب رقم الإخطار."))
        return redirect("dcp:sales_home")
    notification = SalesNotification.objects.filter(kind=kind, number=int(number)).first()
    if notification is None:
        messages.error(request, _t("مفيش {a1} بالرقم {a2}.").format(a1=dict(SALES_KINDS).get(kind), a2=number))
        return redirect("dcp:sales_home")
    if _notice_has_loading(notification):
        messages.error(request, _t("الإخطار {a1}: تم التحميل عليه، مينفعش يتعدل.").format(a1=notification.number))
        return redirect("dcp:sales_home")
    return redirect("dcp:sales_edit", notification.pk)



def _sales_notice(notification, user, kind, changes=None):
    """إشعار لكل المستخدمين: إضافة أو تعديل، وكل تفاصيله."""
    title = f"{notification.kind_label} رقم {notification.number}"
    summary = " · ".join(
        f"{SALES_ITEM_NAME} — {trim_decimal(line.quantity)} {SALES_UNIT_LABELS.get(line.unit, line.unit)}"
        for line in notification.items.all()
    )
    SalesNotice.objects.create(
        kind=kind,
        title=title,
        customer=notification.customer_name,
        item_summary=summary[:160],
        change_summary=(changes or "")[:400],
        actor=user if getattr(user, "is_authenticated", False) else None,
        created_at=timezone.now(),
    )



@login_required(login_url="dcp:login")
def sales_home(request):
    """إخطارات المبيعات: أربع بلاطات، كل واحدة بتفتح صفحتها."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    return render(request, "dcp/sales_home.html", {
        "export_count": SalesNotification.objects.filter(kind="export").count(),
        "local_count": SalesNotification.objects.filter(kind="local").count(),
        "can_edit_notice": _sales_edit_perm(request.user),
        "kinds": [(key, _t(label)) for key, label in SALES_KINDS],
    })



@login_required(login_url="dcp:login")
def sales_export_list(request):
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    rows = list(
        SalesNotification.objects.filter(kind="export")
        .prefetch_related("items", "instalments")
        .order_by("-date", "-pk")
    )
    for row in rows:
        row.edit_locked = _notice_has_loading(row)
    return render(request, "dcp/sales_export_list.html", {
        "rows": rows, "kind": "export", "can_edit_notice": _sales_edit_perm(request.user),
    })



@login_required(login_url="dcp:login")
def sales_local_list(request):
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    rows = list(
        SalesNotification.objects.filter(kind="local")
        .prefetch_related("items", "instalments")
        .order_by("-date", "-pk")
    )
    for row in rows:
        row.edit_locked = _notice_has_loading(row)
    return render(request, "dcp/sales_local_list.html", {
        "rows": rows, "kind": "local", "can_edit_notice": _sales_edit_perm(request.user),
    })



@login_required(login_url="dcp:login")
def sales_new(request, kind):
    """تسجيل إخطار جديد — تصدير أو عميل محلى."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    if kind not in dict(SALES_KINDS):
        return redirect("dcp:sales_home")
    if not _sales_edit_perm(request.user):
        messages.error(request, _t("إدخال الإخطارات محتاج صلاحية «إدخال وتعديل الإخطارات»."))
        return redirect("dcp:sales_home")

    if request.method == "POST":
        target, errors = _sales_apply(request, kind)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            _sales_notice(target, request.user, "add")
            messages.success(request, _t("اتسجل {a1} رقم {a2}.").format(a1=target.kind_label, a2=target.number))
            return redirect("dcp:sales_export" if kind == "export" else "dcp:sales_local")

    return render(request, "dcp/sales_form.html", {
        "kind": kind,
        "form": _sales_form_values(request, kind),
        "units": SALES_UNITS,
        "pallets": SALES_PALLETS,
        "item_name": SALES_ITEM_NAME,
        "item_code": SALES_ITEM_CODE,
        "is_edit": False,
    })



@login_required(login_url="dcp:login")
def sales_view(request, pk):
    """عرض الإخطار للقراءة بس — نفس لغة شاشة الإدخال: نفس الهيدر والكروت وملخص الإخطار."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    notification = get_object_or_404(SalesNotification, pk=pk)
    items = list(notification.items.all())
    instalments = list(notification.instalments.all())
    pallet_labels = dict(SALES_PALLETS)
    unit_labels = dict(SALES_UNITS)
    item_rows = [
        {
            "code": line.code or "—",
            "name": line.name,
            "quantity": trim_decimal(line.quantity) if line.quantity is not None else "—",
            "unit": unit_labels.get(line.unit, line.unit or "—"),
            "note": line.note or "—",
        }
        for line in items
    ]
    inst_rows = [
        {
            "pi": line.pi or "—",
            "batch": line.batch_no or "—",
            "quantity": line.quantity_label,
            "bags": line.bags or "—",
            "sacks": line.sacks or "—",
            "container": line.container_cap or "—",
            "pro": line.pro_date or "—",
            "exp": line.exp_date or "—",
            "pallets": pallet_labels.get(line.pallets, line.pallets or "—"),
        }
        for line in instalments
    ]
    items_total = sum((line.quantity or 0) for line in items)
    inst_total = sum((line.quantity or 0) for line in instalments)
    return render(request, "dcp/sales_view.html", {
        "n": notification,
        "item_rows": item_rows,
        "inst_rows": inst_rows,
        "items_total": trim_decimal(items_total),
        "inst_total": trim_decimal(inst_total),
        "can_edit": _sales_edit_perm(request.user) and not _notice_has_loading(notification),
        "back_url": "dcp:sales_export" if notification.kind == "export" else "dcp:sales_local",
    })



@login_required(login_url="dcp:login")
def sales_edit(request, pk):
    """تعديل إخطار مسجل — أي تغيير بيطلع إشعار لكل المستخدمين."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    notification = get_object_or_404(SalesNotification, pk=pk)
    if not _sales_edit_perm(request.user):
        messages.error(request, _t("تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات»."))
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    if _notice_has_loading(notification):
        messages.error(request, _t("الإخطار {a1}: تم التحميل عليه، مينفعش يتعدل.").format(a1=notification.number))
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    before = _sales_snapshot(notification)

    if request.method == "POST":
        posted_rows = [] if notification.kind == "local" else _sales_instalments_from_post(request)
        needs = [] if notification.kind == "local" else _sales_transfer_needs(notification, posted_rows)
        targets = []
        if needs:
            for other in SalesNotification.objects.exclude(pk=notification.pk).prefetch_related("instalments"):
                targets.append({
                    "id": other.pk,
                    "label": f"{other.kind_label} {other.number} — {other.customer_name}",
                    "pis": [line.pi for line in other.instalments.all() if line.pi],
                })
        pending = []
        for need in needs:
            move_notice = (request.POST.get("move_notice_%s" % need["key"]) or "").strip()
            move_pi = (request.POST.get("move_pi_%s" % need["key"]) or "").strip()
            if not move_notice.isdigit() or not move_pi:
                pending.append(need)
                continue
            target_notice = SalesNotification.objects.filter(pk=int(move_notice)).first()
            target_line = None
            if target_notice is not None:
                target_line = next(
                    (line for line in target_notice.instalments.all()
                     if (line.pi or "").strip().lower() == move_pi.strip().lower()),
                    None,
                )
            if target_line is None:
                need["bad_target"] = True
                pending.append(need)
                continue
            need["target_line"] = target_line

        if pending:
            messages.error(
                request, _t("في تجهيز على دفعة اتشالت أو اتغيّر باتشها أو قلت كميتها — اختار إخطار ودفعة تحوّلهم عليهم الأول."),
            )
            return render(request, "dcp/sales_form.html", {
                "kind": notification.kind,
                "form": _sales_form_values(request, notification.kind, notification),
                "units": SALES_UNITS,
                "pallets": SALES_PALLETS,
                "item_name": SALES_ITEM_NAME,
                "item_code": SALES_ITEM_CODE,
                "is_edit": True,
                "notification": notification,
                "transfers": needs,
                "transfer_targets": targets,
            })

        target, errors = _sales_apply(request, notification.kind, notification)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            # التحويل بعد الحفظ: البجزات المتجهّزة تتنقل للدفعة اللي اختارها
            moved_notes = []
            for need in needs:
                target_line = need.get("target_line")
                if target_line is None:
                    continue
                moved_tons, moved_count = _sales_move_prepared_ids(
                    need["prep_ids"], target_line, Decimal(str(need["move_tons"]))
                )
                if moved_count:
                    moved_notes.append(
                        f"PI {need['pi']}: اتحوّل {trim_decimal(moved_tons)} طن ({moved_count} بجزة) "
                        f"إلى {target_line.notification.kind_label} {target_line.notification.number} · PI {target_line.pi}"
                    )
            after = _sales_snapshot(target)
            changes = []
            for label in before:
                if before.get(label, "") != after.get(label, ""):
                    changes.append(f"{label} من «{before.get(label) or '—'}» إلى «{after.get(label) or '—'}»")
            _sales_notice(target, request.user, "edit", " · ".join(changes + moved_notes))
            messages.success(request, _t("اتحفظ تعديل {a1} رقم {a2}.").format(a1=target.kind_label, a2=target.number))
            for note in moved_notes:
                messages.success(request, note)
            return redirect("dcp:sales_export" if target.kind == "export" else "dcp:sales_local")

    return render(request, "dcp/sales_form.html", {
        "kind": notification.kind,
        "form": _sales_form_values(request, notification.kind, notification),
        "units": SALES_UNITS,
        "pallets": SALES_PALLETS,
        "item_name": SALES_ITEM_NAME,
        "item_code": SALES_ITEM_CODE,
        "is_edit": True,
        "notification": notification,
    })



@login_required(login_url="dcp:login")
def sales_print(request, pk):
    """نسخة الطباعة A4 — نفس الورقة."""
    notification = get_object_or_404(SalesNotification, pk=pk)
    items = list(notification.items.all())
    sheets = list(notification.instalments.all())
    if not sheets:
        sheets = [SalesInstalment(
            notification=notification, pi=notification.pi, batch_no=notification.batch_no,
            bags=notification.bags, sacks=notification.sacks, pallets=notification.pallets,
            container_cap=notification.container_cap, pro_date=notification.pro_date,
            exp_date=notification.exp_date, quantity=notification.total_quantity,
        )]
    for index, sheet in enumerate(sheets, start=1):
        sheet.number_in_notice = index
    return render(request, "dcp/sales_print.html", {
        "n": notification,
        "sheets": sheets,
        "items": items,
        "pad_rows": range(max(0, 3 - len(items))),
        "printed_at": timezone.localtime().strftime("%I:%M %p").lstrip("0"),
    })



@login_required(login_url="dcp:login")
def sales_local_delete(request, pk):
    """مسح إخطار عميل محلي — الأصناف والدفعات بتتمسح معاه."""
    notification = get_object_or_404(SalesNotification, pk=pk, kind="local")
    if request.method != "POST":
        return redirect("dcp:sales_local")
    if not _sales_edit_perm(request.user):
        messages.error(request, _t("حذف الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات»."))
        return redirect("dcp:sales_local")
    if _notice_has_loading(notification):
        messages.error(request, _t("الإخطار {a1}: تم التحميل عليه، مينفعش يتمسح.").format(a1=notification.number))
        return redirect("dcp:sales_local")
    number, name = notification.number, notification.customer_name
    notification.delete()
    messages.success(request, _t("اتحذف إخطار العميل المحلي رقم {a1} — {a2}.").format(a1=number, a2=name))
    return redirect("dcp:sales_local")


@login_required(login_url="dcp:login")
def sales_notices_seen(request):
    """قفل الإشعارات للمستخدم اللي داس «تم»."""
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    raw = request.POST.get("ids") or ""
    ids = [int(part) for part in re.split(r"[,\s]+", raw) if part.isdigit()]
    notices = SalesNotice.objects.filter(pk__in=ids)
    for notice in notices:
        SalesNoticeSeen.objects.get_or_create(notice=notice, user=request.user)
    return JsonResponse({"ok": True, "closed": len(ids)})

