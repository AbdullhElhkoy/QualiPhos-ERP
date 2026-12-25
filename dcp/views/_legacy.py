"""شاشات QualiPhos ERP."""

import json
import os
import random
import re
from uuid import uuid4
from collections import OrderedDict, defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from accounts.models import User
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t

from dcp import charts, listing, pdf, production, rotation, stats, testdata
from dcp.classification import (
    classify_bag, compose_codes, evaluate, final_classification, height_for_pick,
    missing_reasons, white_locked,
)
from dcp.exports import (
    all_bags_workbook, analysis_workbook, classify_workbook, listing_workbook,
)
from dcp import exports
from dcp.templatetags.dcp_numbers import trimnum
from dcp.models import (
    CNumberSettings,
    ChurchBagProduction,
    ChurchAcidIssue,
    CHURCH_ACID_SOURCES,
    ChurchIndustrialConversion,
    ChurchIndustrialIssue,
    LocalLoading,
    LocalLoadingRow,
    LOCAL_LOADING_KINDS,
    ChatMessage,
    ChatRead,
    ChatRoom,
    CLASS_CHOICES,
    DELIVERY_DESTINATIONS,
    LOADING_TYPES,
    Country,
    Customer,
    CustomerReturn,
    CustomerReturnDisposal,
    CUSTOMER_RETURN_DISPOSALS,
    Delivery,
    DeliveryLine,
    ExportBagsContainer,
    ExportBagsLoading,
    PackingBatch,
    PackingBoxNumbers,
    Loading,
    LoadingLine,
    LOADING_SECTIONS,
    PackingSpec,
    Preparation,
    SackGroup,
    WarehouseReturn,
    CLASS_LABELS,
    DISPOSITION,
    DISPOSITION_LABELS,
    PROPERTIES,
    PROPERTY_CODES,
    PROPERTY_LABELS,
    PREPARATION_SECTIONS,
    PROPERTY_UNITS,
    SILO_CHOICES,
    SHIFT_CHOICES,
    SHIFT_GROUP_CHOICES,
    Bag,
    Batch,
    Cycle,
    DcpReport,
    Reason,
    SampleGroup,
    SpecLimit,
    SpecSheet,
    SALES_KINDS,
    SALES_ITEM_CODE,
    SALES_ITEM_NAME,
    SALES_KIND_LABELS,
    SALES_PALLETS,
    SALES_SECTOR,
    SALES_UNIT_LABELS,
    SALES_UNITS,
    SalesNotice,
    SalesNoticeSeen,
    SalesInstalment,
    SalesNotification,
    SalesNotificationItem,
    trim_decimal,
)

from .common_views import can_manage, _shift_guard, _shift_report, _day_shift, _report_or_current, _dec, _as_date, _shift_people, _person_name, SACK_KG, sacks_per_bag, sacks_tons_value, sacks_tons, _ton_rows, _colour_reason, _delivery_when

from .production_views import ALL_BAGS_PER_PAGE, _classify_rows

from .loading_views import LOADING_SECTION_LIST

from .spec_views import spec

from .delivery_views import _bag_for_edit, _bag_from_ton, _delivery_report, _delivery_time, _delivery_window_note, _lock_delivery_tons, _report_from_query

from .preparation_views import _prep_where

from .returns_views import CUSTOMER_RETURN_EDIT_ROLES, _return_tons, _tons_text, return_what

from .packing_views import BATCH_EXPORT_BOX



# ---------------------------------------------------------------------------
# الدخول
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# الرئيسية
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# إنتاج البجزات — شبكة زي الإكسل
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# تقرير مصنع DCP
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# حدود المواصفة
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# أسباب R-C و W-C
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# التحليل
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# التحميل والتجهيز والتسليم والشكاير
# ---------------------------------------------------------------------------



# أقسام قائمة التحميل: ستة أقسام بالترتيب اللي اتحدد، وكل قسم هيتحدد حقوله لوحده.


# تقارير المصنع: خمسة تقارير بالترتيب اللي اتحدد، وكل واحد هيتحدد حقوله لوحده.



# فلاتر البيانات المسجلة: مجموعة وردية (A/B/C/D) في يوم، أو الشيفت الحالي، أو اليوم كله،
# وزيادة عليهم مدى تاريخ اختياري (من/إلى) — لسه موجود لحد ما يتقرر فيه.



# البيانات المسجلة: نفس سبعة أقسام الإدخال بالترتيب والاسم، وكل قسم بيعرض اللي اتسجل فيه.



# كيميائي الوردية بيتختار من الأدوار دي، من ناس الوردية الحالية



# ---------------------------------------------------------------------------
# مرتجع من المخزن: بيلغي تسليم سطر اتسلّم ويرجّع الكمية مكانها
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# مرتجع من العملاء: كمية بالطن من غير رقم طن ولا رقم C
# ---------------------------------------------------------------------------



# الأدوار اللي ليها تعديل ومسح مرتجع العملاء على طول.

# «أو خلال الوردية»: سؤال مفتوح معاه — أي حد شغّال الوردية، ولا الأدوار التلاتة بس؟
# True = أي حد ورديته مفتوحة للتعديل (السلوك الحالي)، False = الأدوار اللي فوق بس.
# التغيير سطر واحد هنا وخلاص.



# التسليم: المخزن واحد، ومفيش كنسة ولا ملاحظة ولا عميل على الشاشة.
# صفوف البداية في شيت التسليم — الشيت بيزيد لوحده مع كل طن بيتكتب.



# ---------------------------------------------------------------------------
# تعديل التسليم: تغيير رقم الطن ورقم الـ C لسطر اتسلّم، أو شيل السطر نفسه.
# نفس نافذة التعديل بتاعة الوردية — مفيش نافذة جديدة.
# ---------------------------------------------------------------------------



# صفوف البداية في شيت تعبئة الشكاير — الشيت بيزيد لوحده مع كل طن بيتكتب.



# حالة خانة التصدير في صفحة باتشات الشكائر. الشغل دلوقتي على المحلي بس،
# والتصدير لسه (كل مساره زي ما هو: الباتشات والأرقام بتتخزن وتتقرا عادي):
#   "hidden" = الخانة مش ظاهرة خالص، والصفحة بتبان خانة واحدة (محلي).
#   "soon"   = الخانة ظاهرة بس مقفولة، وعليها علامة «لسه».
#   "open"   = زي الأول، الخانتين شغالين.
# خانة التصدير مبقتش تتكتب: باتشاتها بتتقرا من الإخطارات. المتغير باقي للتوافق بس.
if BATCH_EXPORT_BOX not in ("hidden", "soon", "open"):
    BATCH_EXPORT_BOX = "open"



@login_required(login_url="dcp:login")
def listing_view(request):
    """البيانات المسجلة — قايمة مسطحة بشكل شيت المستخدم، للعرض بس."""
    filters = listing.filters_from(request)
    data = listing.build(filters)
    return render(request, "dcp/listing.html", {
        "data": data,
        "filters": filters,
        "needs_cycle": bool(filters.get("number")) and not filters.get("cycle"),
        **listing.filter_choices(),
    })


@login_required(login_url="dcp:login")
def listing_xlsx(request):
    filters = listing.filters_from(request)
    data = listing.build(filters)
    content = listing_workbook(data, filters)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="dcp-listing.xlsx"'
    return response


@login_required(login_url="dcp:login")
def listing_print(request):
    filters = listing.filters_from(request)
    data = listing.build(filters)
    return render(request, "dcp/listing_print.html", {"data": data, "filters": filters})


@login_required(login_url="dcp:login")
def sales_orders(request):
    """إخطارات المبيعات: الصفحة جاهزة، والتفاصيل هتتضاف لما يقول."""
    if not can_manage(request.user):
        messages.error(request, "إخطارات المبيعات لرئيس القسم والمدير.")
        return redirect("dcp:home")
    return render(request, "dcp/sales_orders.html", {})



# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------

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
    if can_manage(user) or getattr(user, "can_enter_notices", False) or getattr(user, "is_superuser", False):
        return None
    messages.error(request, "إخطارات المبيعات محتاجة صلاحية «إدخال وتعديل الإخطارات».")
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


def _sales_apply(request, kind, notification=None):
    """حفظ الإخطار من البوست. بيرجع (الإخطار، قايمة أخطاء)."""
    values = _sales_form_values(request, kind, notification)
    errors = []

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

    items = _sales_items_from_post(request)
    if not items:
        errors.append("لازم سطر صنف واحد على الأقل بكمية.")

    instalments = _sales_instalments_from_post(request)
    if not instalments:
        errors.append("لازم دفعة واحدة على الأقل: PI وباتش وكمية.")
    elif len(instalments) > 10:
        errors.append("الحد الأقصى 10 دفعات في الإخطار الواحد.")
    else:
        for number_row, row in enumerate(instalments, start=1):
            if kind == "export" and not row["pi"]:
                errors.append(f"الدفعة {number_row}: PI مطلوب.")
            if not row["batch_no"]:
                errors.append(f"الدفعة {number_row}: الباتش مطلوب.")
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
    return target, []


# تعديل الإخطار: نفس مجموعة الأدوار اللي بتعدّل وتمسح مرتجع العملاء.
SALES_EDIT_ROLES = CUSTOMER_RETURN_EDIT_ROLES


def _sales_edit_perm(user):
    """إدخال الإخطارات وتعديلها: صلاحية «إدخال وتعديل الإخطارات» على الحساب نفسه."""
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(getattr(user, "is_superuser", False) or getattr(user, "can_enter_notices", False))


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
        messages.error(request, "تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_home")
    kind = (request.POST.get("kind") or "").strip()
    number = (request.POST.get("number") or "").strip()
    if kind not in dict(SALES_KINDS) or not number.isdigit():
        messages.error(request, "اختار النوع واكتب رقم الإخطار.")
        return redirect("dcp:sales_home")
    notification = SalesNotification.objects.filter(kind=kind, number=int(number)).first()
    if notification is None:
        messages.error(request, f"مفيش {dict(SALES_KINDS).get(kind)} بالرقم {number}.")
        return redirect("dcp:sales_home")
    if _notice_has_loading(notification):
        messages.error(request, f"الإخطار {notification.number}: تم التحميل عليه، مينفعش يتعدل.")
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


def _activity_stream(limit=240):
    """سجل النشاط: كل حركة في النظام كجملة واحدة، الأحدث فوق.

    مبنى من السجلات اللي ليها وقت وصاحب — مفيش جدول جديد.
    """
    items = []

    section_labels = {
        "production": "الإنتاج", "packing": "التعبئة", "delivery": "التسليم",
        "sales": "إخطارات المبيعات", "accounts": "المستخدمين", "other": "النظام",
    }

    def add(when, section, actor, verb, object_text, detail="", url=""):
        label = ""
        if actor is not None and getattr(actor, "is_authenticated", False):
            label = actor.get_full_name() or actor.username
        label = label or "النظام"
        items.append({
            "when": when, "section": section, "section_label": section_labels.get(section, "النظام"),
            "actor_label": label, "initial": label.strip()[:1],
            "verb": verb, "object_text": object_text, "detail": detail, "url": url,
        })

    for report in DcpReport.objects.select_related("created_by").order_by("-created_at")[:40]:
        count = report.bags.count()
        if not count:
            continue
        add(report.created_at, "production", report.created_by, "أنتج",
            f"{trim_decimal(report.tons)} طن بجزات",
            f"{report.date:%d/%m/%Y} · {report.shift_label} · {report.code} · {count} بجزة",
            reverse("dcp:reports"))

    for prep in Preparation.objects.select_related(
        "created_by", "bag", "notification", "instalment"
    ).order_by("-prepared_at")[:20]:
        section_label = dict(PREPARATION_SECTIONS).get(prep.section, "")
        where = _prep_where(prep)
        if prep.sacks_count:
            what = f"{sacks_tons(prep.sacks_count)} طن شكاير"
        else:
            what = "طن بجزات"
        detail = f"بجزة {prep.bag.label}"
        if section_label:
            detail = f"{section_label} · {detail}"
        if where:
            detail += f" · {where}"
        target = reverse("dcp:preparation")
        if prep.section:
            target = reverse("dcp:preparation_section", args=[prep.section])
        add(prep.prepared_at, "packing", prep.created_by, "جهّز", what, detail, target)

    for loading in Loading.objects.select_related("created_by", "customer").order_by("-loaded_at")[:20]:
        add(loading.loaded_at, "delivery", loading.created_by, "حمّل",
            f"{loading.bags_count} بجزة",
            f"{loading.customer} · {loading.get_loading_type_display()}",
            reverse("dcp:records_loading"))

    for delivery in Delivery.objects.select_related("created_by", "customer").order_by("-delivered_at")[:30]:
        lines = list(delivery.lines.all())
        bag_lines = [line for line in lines if line.bag_id]
        sack_lines = [line for line in lines if line.sack_group_id]
        bags = len(bag_lines)
        sack_tons = sum(
            (
                Decimal(line.sack_group.sacks_count or 0) * Decimal(line.sack_group.weight_per_sack_kg or SACK_KG)
                for line in sack_lines
            ),
            Decimal("0"),
        ) / Decimal("1000")
        sack_tons_text = trim_decimal(sack_tons)
        if bags and sack_lines:
            what = f"{bags} بجزة و{sack_tons_text} طن شكاير"
        elif bags:
            what = f"{bags} بجزة"
        else:
            what = f"{sack_tons_text} طن شكاير"
        detail = delivery.destination_label
        if delivery.customer:
            detail = f"{detail} · {delivery.customer}"
        # الرابط بيفتح شيت «ما تم تسليمه» بتاع نفس الوردية، ويقف على الطن اللي اتسلّم.
        if sack_lines:
            target = reverse("dcp:delivery_sacks_done")
            anchor = f"focus-sack-{sack_lines[0].pk}"
        elif bag_lines:
            target = reverse("dcp:delivery_bags_done")
            anchor = f"focus-bag-{bag_lines[0].pk}"
        else:
            target, anchor = reverse("dcp:delivery"), ""
        if delivery.report_id:
            target += f"?report={delivery.report_id}"
        add(delivery.delivered_at, "delivery", delivery.created_by, "سلّم", what, detail,
            f"{target}#{anchor}" if anchor else target)

    # المرتجع الجماعي بيظهر حركة واحدة بعدد الأطنان، والفردي بيفضل سطر لوحده.
    return_groups = OrderedDict()
    for record in WarehouseReturn.objects.select_related("created_by", "bag").order_by("-returned_at")[:60]:
        key = record.batch_key or f"one-{record.pk}"
        return_groups.setdefault(key, []).append(record)
    for key, records in list(return_groups.items())[:20]:
        first = records[0]
        target = reverse("dcp:return_done")
        if first.report_id:
            target += f"?report={first.report_id}"
        if first.batch_key:
            total = sum((_return_tons(record) for record in records), Decimal("0"))
            add(first.returned_at, "delivery", first.created_by, "رجّع",
                _t("{tons} طن · {count} سطر").format(tons=_tons_text(total), count=len(records)),
                _t("مرتجع من المخزن") + " · " + _t("مرتجع جماعي"),
                f"{target}&batch={first.batch_key}#focus-batch-{first.batch_key}")
        else:
            add(first.returned_at, "delivery", first.created_by, "رجّع",
                return_what(first),
                f"{_t('مرتجع من المخزن')} · التسليم كان {first.delivery_at:%Y-%m-%d %H:%M}",
                f"{target}#focus-return-{first.pk}")

    for record in CustomerReturn.objects.select_related(
        "created_by", "edited_by", "deleted_by"
    ).order_by("-created_at")[:20]:
        link = reverse("dcp:return_customers") + f"#focus-cr-{record.pk}"
        what = _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons))
        who = _t("مرتجع من العملاء") + f" · {record.customer_name}"
        add(record.created_at, "delivery", record.created_by, "رجّع", what, who, link)
        if record.edited_at is not None:
            add(record.edited_at, "delivery", record.edited_by, "عدّل",
                _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons)),
                who + " · " + _t("تعديل مرتجع عميل"), link)
        if record.deleted_at is not None:
            add(record.deleted_at, "delivery", record.deleted_by, "مسح",
                _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons)),
                who + " · " + _t("مسح مرتجع عميل"), link)

    for disposal in CustomerReturnDisposal.objects.select_related(
        "created_by", "deleted_by", "customer_return"
    ).order_by("-created_at")[:20]:
        link = reverse("dcp:return_customers") + f"#focus-cr-{disposal.customer_return_id}"
        who = (
            _t("مرتجع من العملاء")
            + f" · {disposal.customer_return.customer_name} · {disposal.get_kind_display()}"
        )
        add(disposal.created_at, "delivery", disposal.created_by, "تصرف",
            _t("{tons} طن").format(tons=trim_decimal(disposal.tons)), who, link)
        if disposal.deleted_at is not None:
            add(disposal.deleted_at, "delivery", disposal.deleted_by, "مسح",
                _t("تصرف {tons} طن").format(tons=trim_decimal(disposal.tons)),
                who + " · " + _t("مسح تصرف"), link)

    for notification in SalesNotification.objects.select_related("created_by").order_by("-created_at")[:30]:
        add(notification.created_at, "sales", notification.created_by, "أضاف",
            f"{notification.kind_label} رقم {notification.number}",
            f"{notification.customer_name} · {notification.quantity_label}",
            reverse("dcp:sales_print", args=[notification.pk]))

    for notice in SalesNotice.objects.select_related("actor").filter(kind="edit").order_by("-created_at")[:30]:
        add(notice.created_at, "sales", notice.actor, "عدّل", notice.title,
            notice.change_summary or notice.customer, "")

    items.sort(key=lambda item: item["when"], reverse=True)
    return items[:limit]


def _chat_mark_read(room, user):
    ChatRead.objects.update_or_create(
        room=room, user=user, defaults={"last_read_at": timezone.now()}
    )


def _chat_unread(room, user):
    """عدد الرسايل اللي المستخدم لسه ما شفهاش في الغرفة."""
    read = ChatRead.objects.filter(room=room, user=user).first()
    since = read.last_read_at if read else user.date_joined
    return room.messages.filter(created_at__gt=since).exclude(author=user).count()


def _chat_rooms(user):
    """الغرف اللي المستخدم شايفها، ومعاها آخر رسالة وعدد غير المقروء."""
    rooms = [ChatRoom.general()]
    if getattr(user, "shift_group", ""):
        rooms.append(ChatRoom.shift(user.shift_group))
    rooms.extend(
        ChatRoom.objects.filter(kind=ChatRoom.KIND_DM, dm_key__contains=str(user.pk))
    )
    rows = []
    for room in rooms:
        last = room.messages.select_related("author").order_by("-created_at").first()
        rows.append({
            "room": room,
            "last": last,
            "unread": _chat_unread(room, user),
            "title": room.title if room.kind != ChatRoom.KIND_DM else (
                room.partner(user).get_full_name() if room.partner(user) else room.title
            ),
            "subtitle": (
                room.partner(user).role_label if room.kind == ChatRoom.KIND_DM and room.partner(user) else ""
            ),
        })
    return rows


@login_required(login_url="dcp:login")
def chat_home(request):
    """الشات: العام، ورديتي، والرسايل الشخصية."""
    rows = _chat_rooms(request.user)
    general = [row for row in rows if row["room"].kind == ChatRoom.KIND_GENERAL]
    shifts = [row for row in rows if row["room"].kind == ChatRoom.KIND_SHIFT]
    dms = [row for row in rows if row["room"].kind == ChatRoom.KIND_DM]
    return render(request, "dcp/chat_home.html", {
        "general": general,
        "shifts": shifts,
        "dms": dms,
    })


@login_required(login_url="dcp:login")
def chat_room(request, pk):
    """محادثة واحدة: الرسايل، وإرسال رسالة جديدة."""
    room = get_object_or_404(ChatRoom, pk=pk)
    if not room.sees(request.user):
        return render(request, "dcp/forbidden.html", status=403)

    if request.method == "POST":
        text = (request.POST.get("text") or "").strip()
        if text:
            ChatMessage.objects.create(room=room, author=request.user, text=text[:2000])
        _chat_mark_read(room, request.user)
        return redirect("dcp:chat_room", pk=room.pk)

    messages = list(room.messages.select_related("author").order_by("-created_at")[:80])
    messages.reverse()
    _chat_mark_read(room, request.user)

    title = room.title
    subtitle = ""
    if room.kind == ChatRoom.KIND_DM:
        other = room.partner(request.user)
        title = other.get_full_name() or other.username if other else room.title
        subtitle = other.role_label if other else ""
    elif room.kind == ChatRoom.KIND_GENERAL:
        subtitle = f"{get_user_model().objects.filter(is_active=True).count()} عضو"
    else:
        subtitle = f"أعضاء وردية {room.shift_group} بس"

    return render(request, "dcp/chat_room.html", {
        "room": room,
        "messages": messages,
        "chat_title": title,
        "chat_subtitle": subtitle,
        "last_id": messages[-1].pk if messages else 0,
    })


@login_required(login_url="dcp:login")
def chat_poll(request, pk):
    """الرسايل الجديدة بعد رقم معين — للتحميل التلقائي كل ١٢ ثانية."""
    room = get_object_or_404(ChatRoom, pk=pk)
    if not room.sees(request.user):
        return JsonResponse({"messages": []}, status=403)
    after = request.GET.get("after") or "0"
    try:
        after = int(after)
    except ValueError:
        after = 0
    fresh = room.messages.select_related("author").filter(pk__gt=after).order_by("created_at")[:50]
    _chat_mark_read(room, request.user)
    return JsonResponse({
        "messages": [
            {
                "id": message.pk,
                "author": message.author_label,
                "initial": message.initial,
                "text": message.text,
                "time": timezone.localtime(message.created_at).strftime("%I:%M %p").lstrip("0"),
                "mine": message.author_id == request.user.pk,
            }
            for message in fresh
        ]
    })


@login_required(login_url="dcp:login")
def chat_new(request):
    """اختيار شخص لبدء محادثة شخصية."""
    others = get_user_model().objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("first_name", "username")
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=request.POST.get("user_id"))
        if target.pk == request.user.pk:
            return redirect("dcp:chat_new")
        room = ChatRoom.dm(request.user, target)
        return redirect("dcp:chat_room", pk=room.pk)
    return render(request, "dcp/chat_new.html", {"others": others})


@login_required(login_url="dcp:login")
def activity_feed(request):
    """سجل النشاط: كل حركة في النظام كجملة واحدة، الأحدث فوق."""
    stream = _activity_stream()
    paginator = Paginator(stream, 30)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "dcp/activity_feed.html", {
        "activities": page_obj.object_list,
        "page_obj": page_obj,
        "total": paginator.count,
    })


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
        "kinds": SALES_KINDS,
    })


@login_required(login_url="dcp:login")
def sales_export_list(request):
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    rows = list(SalesNotification.objects.filter(kind="export").prefetch_related("items", "instalments"))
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
    rows = list(SalesNotification.objects.filter(kind="local").prefetch_related("items", "instalments"))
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
        messages.error(request, "إدخال الإخطارات محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_home")

    if request.method == "POST":
        target, errors = _sales_apply(request, kind)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            _sales_notice(target, request.user, "add")
            messages.success(request, f"اتسجل {target.kind_label} رقم {target.number}.")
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
        messages.error(request, "تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    if _notice_has_loading(notification):
        messages.error(request, f"الإخطار {notification.number}: تم التحميل عليه، مينفعش يتعدل.")
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    before = _sales_snapshot(notification)

    if request.method == "POST":
        posted_rows = _sales_instalments_from_post(request)
        needs = _sales_transfer_needs(notification, posted_rows)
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
                request,
                "في تجهيز على دفعة اتشالت أو اتغيّر باتشها أو قلت كميتها — اختار إخطار ودفعة تحوّلهم عليهم الأول.",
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
            messages.success(request, f"اتحفظ تعديل {target.kind_label} رقم {target.number}.")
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
