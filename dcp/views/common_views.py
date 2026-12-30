"""Common helpers shared by the view modules (moved verbatim)."""

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from accounts.models import User
from django.utils.translation import gettext as _t
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from dcp import rotation
from dcp.models import DeliveryLine, SackGroup, DcpReport, trim_decimal


def json_for_script(value):
    """JSON آمن للوضع جوه <script>.

    json.dumps ما بيهرّبش علامة <، فأي نص فيه </script> (اسم عميل، رقم PI،
    كود باتش) بيقفل التاج ويكمّل HTML — يعني كود بيتنفذ في متصفح اللي بيفتح
    الشاشة. بنكتب < كـ \\u003C، وJSON بيرجّعها < عادي.
    """
    return json.dumps(value, ensure_ascii=False, default=str).replace("<", "\\u003C")


def safe_next(request, default="dcp:home", source=None):
    """الوجهة بعد العملية: من الطلب لو على نفس الموقع، وإلا الافتراضي."""
    values = source if source is not None else request.POST
    target = (values.get("next") or "").strip()
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return default



def is_department_head(user):
    """حدود المواصفة: رئيس القسم بس — لا المدير ولا أي دور تاني."""
    if not user.is_authenticated:
        return False
    return getattr(user, "role", "") == "department_head"



def can_manage(user):
    """حدود المواصفة والأسباب والحسابات: رئيس القسم أو المدير."""
    if not user.is_authenticated:
        return False
    return bool(getattr(user, "can_manage", False))



def _shift_guard(request, bags=()):
    """رسالة رفض لو المستخدم مش مسموح له يكتب على الوردية دي، أو على وردية أي
    بجزة من البجزات المذكورة. نفس قاعدة شاشات الإدخال: الدور + مدة السماح +
    مجموعة الوردية. المدير ورئيس القسم بيمروا دايماً."""
    report_now, _shift = _shift_report(timezone.now())
    if report_now is not None:
        allowed, reason = rotation.can_edit(request.user, report_now)
        if not allowed:
            return reason
    for bag in bags:
        if bag.report_id is None:
            continue
        allowed, reason = rotation.can_edit(request.user, bag.report)
        if not allowed:
            return f"البجزة {bag.number}: {reason}"
    return ""



def _report_or_current(request):
    """الوردية المطلوبة من الرابط، وإلا وردية الحساب الحالية."""
    chosen = request.GET.get("report") or ""
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
        if report is not None:
            return report
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    return report



def _dec(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return Decimal(value.replace("٫", "."))
    except (InvalidOperation, AttributeError):
        return None



def _as_date(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return timezone.localdate()



def _shift_report(moment):
    """الوردية اللي الحركة دي وقعت فيها — من دورة الورديات."""
    shift = rotation.shift_at(moment)
    return DcpReport.objects.filter(
        date=shift["date"], shift_no=shift["slot"], shift_group=shift["group"]
    ).first(), shift



def _day_shift():
    """اليوم والوردية اللي بيتكتبوا تحت كل تقرير."""
    moment = timezone.now()
    shift = rotation.shift_at(moment)
    return {
        "date": timezone.localdate(moment),
        "group": shift.get("group", ""),
        "slot_label": shift.get("slot_label", ""),
        "start": shift.get("start"),
        "end": shift.get("end"),
    }



CHEMIST_ROLES = ("chemist", "shift_head", "supervisor")



def _shift_people():
    """ناس الوردية اللي ينفع يكونوا كيميائي: كميائي أو رئيس وردية أو مشرف.

    بيفضّل اللي مجموعته هي مجموعة الوردية الحالية، ولو مفيش ولا واحد
    بيرجّع كل الناس بالأدوار دي عشان الشاشة ما تفضلش فاضية.
    """
    group = rotation.shift_at(timezone.now()).get("group", "")
    people = list(
        User.objects.filter(is_active=True, role__in=CHEMIST_ROLES).order_by("role", "first_name", "username")
    )
    same = [person for person in people if group and person.shift_group == group]
    return same or people



def _person_name(user):
    return (user.get_full_name() or user.username) if user is not None else ""



SACK_KG = Decimal("25")



def sacks_per_bag(bag):
    """الشكارة ٢٥ كجم — عدد الشكاير بيتقرا من وزن البجزة نفسها."""
    weight = bag.weight_kg or Decimal("0")
    return int((Decimal(weight) / SACK_KG).to_integral_value(rounding="ROUND_HALF_UP"))



def sacks_tons_value(count, weight_per_sack_kg=None):
    """طن الشكاير كرقم — للجمع والحساب، مش للعرض."""
    weight = Decimal(str(weight_per_sack_kg or SACK_KG))
    return Decimal(count or 0) * weight / Decimal("1000")



def sacks_tons(count, weight_per_sack_kg=None):
    """طن شكاير: عدد الشكاير × وزن الشيكارة ÷ ١٠٠٠.

    التخزين فضل عدد شكاير زي ما هو — ده عرض بالطن بس.
    """
    return trim_decimal(sacks_tons_value(count, weight_per_sack_kg))



def _delivery_when(delivery):
    """وقت التسليم بالتوقيت المحلي: التاريخ، والوردية لو مسجلة."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    text = f"{moment:%d/%m/%Y}"
    if delivery.report_id:
        text += f" · {_t('وردية')} {delivery.report.code}"
    return text



def _colour_reason(bag):
    """سبب اللون: بيتقرا من تصنيف البجزة — الأحمر من R-C والأبيض من W-C.

    المصدر بجزة نفسها، ولو فاضية بياخد من العينة الممثلة، عشان الصف يورّي
    السبب اللي التصنيف شايله من غير ما حد يكتبه.
    """
    if bag is None:
        return ""
    group = bag.group if bag.group_id else None
    side = (bag.classification or "").strip().upper()
    if side not in ("R", "W"):
        side = (bag.classification_override or "").strip().upper()
    if side not in ("R", "W"):
        side = (bag.color_mark or "").strip().upper()
    if side not in ("R", "W") and group is not None:
        side = (group.classification or "").strip().upper()
    if side == "R":
        sources = (
            (bag.rc_reason, bag.rc_codes),
            (getattr(group, "rc_reason", None), getattr(group, "rc_codes", "")),
        )
    elif side == "W":
        sources = (
            (bag.wc_reason, bag.wc_codes),
            (getattr(group, "wc_reason", None), getattr(group, "wc_codes", "")),
        )
    else:
        return ""
    for reason, codes in sources:
        if reason is not None:
            text = (reason.label or reason.code or "").strip()
            if text:
                return text
        codes = (codes or "").strip()
        if codes:
            return codes
    cause = bag.physical_cause if bag.physical_cause_id else None
    if cause is not None:
        return (cause.label or cause.code or "").strip()
    return ""



def _ton_rows(bags):
    """كل طن (بجزة) ببياناته: كود العينة، تاريخ الإنتاج، التصنيف، سبب اللون، وحالته."""
    delivered = {}
    for line in (
        DeliveryLine.objects.filter(bag__in=bags)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
    ):
        delivered.setdefault(line.bag_id, line.delivery)
    # الطن اللي خرج شكاير متسلّمة بيسجل تسليم على مجموعة الشكاير مش على البجزة،
    # فحالة الطن لازم تقراه كمان عشان متفضلش «متاح» بعد ما الطن يخرج.
    sack_delivered = {}
    for line in (
        DeliveryLine.objects.filter(sack_group__source_bag__in=bags)
        .select_related("delivery__report", "sack_group")
        .order_by("-delivery__delivered_at")
    ):
        sack_delivered.setdefault(line.sack_group.source_bag_id, line.delivery)
    packed = set(
        SackGroup.objects.filter(source_bag__in=bags).values_list("source_bag_id", flat=True)
    )
    rows = {}
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        if key in rows:
            continue
        delivery = delivered.get(bag.pk)
        sacks_delivery = None if delivery is not None else sack_delivered.get(bag.pk)
        detail = ""
        if delivery is not None:
            detail = _delivery_when(delivery)
        elif sacks_delivery is not None:
            detail = _delivery_when(sacks_delivery) + " · شكاير"
        rows[key] = {
            # رقم الـ C رقم بس — الحرف C مش جزء من الرقم.
            "code": str(bag.cycle.number) if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "reason": _colour_reason(bag),
            "status": "متاح" if not detail else "تم التسليم",
            "status_detail": detail,
            "delivered": bool(detail),
            "packed": bag.pk in packed,
        }
        rows.setdefault(f"num-{bag.number}", {"cycles": []})
        rows[f"num-{bag.number}"]["cycles"].append(bag.cycle.number if bag.cycle_id else 0)
    return rows


def stash_post(request, key, rows=None):
    """نحتفظ باللي اتكتب عشان الصفحة اللي بعد الـ redirect ترجّعه زي ما هو.

    rows: {رقم الصف (من الصفر): رسالته} — عشان الصف الغلط يتعلّم لوحده.
    """
    data = {name: list(values) for name, values in request.POST.lists() if name != "csrfmiddlewaretoken"}
    request.session["_posted_" + key] = data
    request.session["_posted_rows_" + key] = rows or {}


def pop_post_rows(request, key):
    """رسايل الصفوف المرفوضة، مرة واحدة بس."""
    return request.session.pop("_posted_rows_" + key, {})


def pop_post(request, key):
    """اللي اتكتب في حفظ مرفوض، مرة واحدة بس."""
    return request.session.pop("_posted_" + key, None)
