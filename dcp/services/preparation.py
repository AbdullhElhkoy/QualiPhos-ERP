"""طبقة خدمات التجهيز: قواعد التجهيز والتحقق والحفظ بره الـview.

الـview بيقرأ الطلب ويطلع الرسائل بس. القفل والفحوص والكتابة هنا، والفحص
والكتابة في نفس الـtransaction اللي الـview فاتحه.
"""

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _t

from dcp.models import (
    DeliveryLine, LoadingLine, Preparation, SackGroup, SalesNotification, wasted_numbers,
)
from dcp.services import packing_side


def _info(section):
    """إعدادات القسم من الخريطة (PREP_SECTIONS) — استيراد وقت النداء عشان مفيش دورة."""
    from dcp.views.preparation_views import PREP_SECTIONS

    return PREP_SECTIONS[section]


def prep_where(prep):
    """«إخطار تصدير 1042 · PI G115» — فين الطن ده اتجهّز."""
    if prep is None:
        return ""
    parts = []
    if prep.notification_id:
        parts.append(f"{_t(prep.notification.kind_label)} {prep.notification.number}")
    if prep.instalment_id and prep.instalment.pi:
        parts.append(f"PI {prep.instalment.pi}")
    if not parts and prep.packing_batch:
        parts.append(f"{_t('باتش')} {prep.packing_batch}")
    return " · ".join(parts)


def resolve_notice(info, post):
    """الإخطار والـPI من الطلب. (رقم الإخطار، الـPI، الإخطار، الدفعة، المشاكل)."""
    notice_no = (post.get("notice") or "").strip() if info.get("notice", True) else ""
    pi = (post.get("pi") or "").strip() if info.get("notice", True) else ""
    problems = []
    notification = None
    instalment = None
    if info.get("notice", True) and not notice_no.isdigit():
        problems.append("رقم الإخطار مطلوب.")
    elif info.get("notice", True):
        notification = SalesNotification.objects.filter(
            kind=info["kind"], number=int(notice_no)
        ).first()
        if notification is None:
            problems.append(f"الإخطار رقم {notice_no} مش موجود.")
    if notification is not None:
        lines = list(notification.instalments.all())
        if not pi:
            problems.append("رقم الـ PI مطلوب.")
        else:
            instalment = next(
                (line for line in lines if (line.pi or "").strip().lower() == pi.lower()),
                None,
            )
            if instalment is None:
                problems.append(f"PI {pi} مش في الإخطار {notice_no}.")
    return notice_no, pi, notification, instalment, problems


def validate_rows(section, rows, instalment, notification=None):
    """(الصفوف الجاهزة، المشاكل) — قفل الأطنان الأول، وبعدين كل فحوص التجهيز.

    مفيش كتابة هنا. القفل بيتاخد قبل أي فحص، فالطلبين اللي على نفس الطن ما
    يعدّوش الاتنين.
    """
    from dcp.views.delivery_views import _lock_delivery_tons, _bag_from_ton

    info = _info(section)
    problems = []
    prepared_rows = []
    resolved = []
    for row in rows:
        bag, bag_problem = _bag_from_ton(row["ton"], row["code"])
        if bag is None:
            problems.append(bag_problem)
            continue
        resolved.append((row, bag))

    _lock_delivery_tons([bag.pk for _row, bag in resolved])

    seen = set()
    for row, bag in resolved:
        label = row["ton"]
        wasted_pallet = (
            SackGroup.objects.filter(source_bag=bag)
            .values_list("pallet_no", flat=True)
            .first()
        )
        if wasted_pallet in wasted_numbers():
            problems.append(f"الطن {label}: اتحوّل هادر — مش بيتجهّز تاني.")
            continue

        # نوع التعبئة مقفول: طن متعبّى محلي ما يتجهّزش تصدير، والعكس.
        side = packing_side.ton_side(bag)
        if side and side != info["kind"]:
            problems.append(packing_side.refusal(label, side, info["kind"]))
            continue
        if bag.pk in seen:
            problems.append(f"الطن {label}: مكرر في الشيت.")
            continue
        seen.add(bag.pk)

        if info["sacks"] and not info.get("notice", True):
            # المحلي: الافتراضي عدد شكاير البالة (٤٠ لكل طن)، وينفع يتجهّز أقل
            # والباقي يفضل مش متجهّز.
            packed_group = SackGroup.objects.filter(source_bag=bag).first()
            pallet_sacks = packed_group.sacks_count if packed_group is not None else 0
            if pallet_sacks <= 0:
                problems.append(f"الطن {label}: مش متعبّى شكاير.")
                continue
            already = (
                Preparation.objects.filter(bag=bag).aggregate(total=Sum("sacks_count"))["total"]
                or 0
            )
            remaining = pallet_sacks - already
            if remaining <= 0:
                problems.append(f"الطن {label}: متجهّز بالكامل قبل كده.")
                continue
            try:
                wanted = int(row["sacks"] or remaining)
            except ValueError:
                wanted = 0
            if wanted <= 0:
                problems.append(f"الطن {label}: عدد الشكاير مطلوب.")
                continue
            if wanted > remaining:
                problems.append(f"الطن {label}: الباقي على البالة {remaining} شيكارة بس.")
                continue
            sacks_count = wanted
        elif info["sacks"]:
            try:
                sacks_count = int(row["sacks"] or "0")
            except ValueError:
                sacks_count = 0
            if sacks_count <= 0:
                problems.append(f"الطن {label}: عدد الشكاير مطلوب.")
                continue
        else:
            sacks_count = 0

        bag_line = DeliveryLine.objects.filter(bag=bag).exists()
        sack_line = DeliveryLine.objects.filter(sack_group__source_bag=bag).exists()
        if info["sacks"] and not sack_line:
            problems.append(f"الطن {label}: مش متسلّم شكاير.")
            continue
        if not info["sacks"] and not bag_line:
            problems.append(f"الطن {label}: مش متسلّم بجزات.")
            continue

        # البجزات (مش الشكاير) لسه بتتجهّز مرة واحدة، والشكاير بتتجهّز على دفعات
        if not info["sacks"]:
            previous = Preparation.objects.filter(bag=bag).select_related(
                "notification", "instalment"
            ).first()
            if previous is not None:
                where = prep_where(previous)
                problems.append(
                    f"الطن {label}: متجهّز قبل كده" + (f" في {where}" if where else "") + "."
                )
                continue

        loading_line = LoadingLine.objects.filter(bag=bag).select_related("loading").first()
        if loading_line is not None:
            problems.append(f"الطن {label}: متحمّل قبل كده.")
            continue

        pack_batch = ""
        if not info.get("notice", True):
            packed_group = SackGroup.objects.filter(source_bag=bag).first()
            pack_batch = (packed_group.batch_code or "").strip() if packed_group else ""
        batch_no = (instalment.batch_no or "").strip() if instalment is not None else pack_batch
        bag_batch = (bag.batch.code if bag.batch_id else "").strip()
        if batch_no and bag_batch and bag_batch.lower() != batch_no.lower():
            problems.append(f"الطن {label}: باتشه {bag_batch} مش باتش الدفعة {batch_no}.")
            continue

        prepared_rows.append({"bag": bag, "sacks": sacks_count, "batch": batch_no})

    return prepared_rows, problems


def save_rows(section, rows, notification=None, instalment=None, user=None):
    """يحفظ صفوف التجهيز في transaction واحد، ويرجّع اللي اتحفظ."""
    from dcp.views.common_views import _shift_report

    saved = []
    with transaction.atomic():
        report = _shift_report(timezone.now())[0]
        for row in rows:
            saved.append(
                Preparation.objects.create(
                    bag=row["bag"],
                    section=section,
                    notification=notification,
                    instalment=instalment,
                    packing_batch=row["batch"],
                    sacks_count=row["sacks"],
                    created_by=user,
                    report=report,
                )
            )
    return saved


def summary(rows, info):
    """«٣ طن · ١٢٠ شيكارة» — وصف اللي اتجهّز للرسالة."""
    what = f"{len(rows)} طن"
    if info["sacks"]:
        total_sacks = sum(row["sacks"] for row in rows)
        what = f"{len(rows)} طن · {total_sacks} شيكارة"
    return what
