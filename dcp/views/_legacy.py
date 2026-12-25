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



# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------



# تعديل الإخطار: نفس مجموعة الأدوار اللي بتعدّل وتمسح مرتجع العملاء.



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



