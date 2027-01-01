"""delivery_views: moved verbatim out of dcp/views.py."""

from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _t
from dcp import rotation
from dcp.models import DELIVERY_DESTINATIONS, Delivery, DeliveryLine, SackGroup, Bag, DcpReport, trim_decimal
from .common_views import json_for_script, stash_post, pop_post, pop_post_rows, _shift_guard, _shift_report, _person_name, sacks_tons, _ton_rows


def _row_messages(problems):
    """رسايل الصفوف من نصوص «الصف N: ...» — مفتاحها رقم الصف من الصفر."""
    import re

    found = {}
    for text in problems or []:
        match = re.match(r"^الصف (\d+):\s*(.*)$", (text or "").strip())
        if match:
            found[int(match.group(1)) - 1] = match.group(2)
    return found


@login_required(login_url="dcp:login")
def delivery_hub(request):
    if request.method == "POST":
        messages.error(request, _t("التسليم ما اتسجلش. اختار نوع التسليم وافتح النموذج الجديد."))
        return redirect("dcp:delivery")
    return render(request, "dcp/delivery_hub.html", {
        "deliveries": Delivery.objects.select_related("customer").prefetch_related("lines")[:20],
    })



def _delivery_window_note(request, report):
    # وردية لسه ما اتسجلش فيها حاجة = مفيش تقرير، ومفيش نافذة تعديل عليها.
    if report is None:
        return False, _t("الوردية دي لسه ما اتسجلش فيها حاجة — مفيش حاجة تتعدل عليها."), ""
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    return can_edit, cannot_reason, rotation.window_text(request.user, report)



@login_required(login_url="dcp:login")
def delivery_bags_done(request):
    """ما تم تسليمه بجزات في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows = [
        {
            "number": line.bag.number,
            "code": line.bag.cycle.number if line.bag.cycle_id else "",
            "classification": line.bag.classification,
            "when": _delivery_time(line.delivery),
            "focus": f"focus-bag-{line.pk}",
        }
        for line in _delivery_saved_lines(report)
    ]
    return render(request, "dcp/delivery_bags_done.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })



@login_required(login_url="dcp:login")
def delivery_sacks_done(request):
    """ما تم تسليمه شكاير في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows = [
        {
            "number": line.sack_group.source_bag.number,
            "code": line.sack_group.source_bag.cycle.number if line.sack_group.source_bag.cycle_id else "",
            "batch": line.sack_group.batch_code,
            "sacks": line.sack_group.sacks_count,
            "tons": sacks_tons(line.sack_group.sacks_count, line.sack_group.weight_per_sack_kg),
            "when": _delivery_time(line.delivery),
            "focus": f"focus-sack-{line.pk}",
        }
        for line in _delivery_saved_sacks(report)
    ]
    return render(request, "dcp/delivery_sacks_done.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })



def _lock_delivery_tons(ids):
    # Both packing and delivery take the same locks, in the same order.
    list(Bag.objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))



DELIVERY_BROOM_KG = Decimal("0")



DELIVERY_START_ROWS = 3



def _delivery_report():
    """وردية التسليم: نفس وردية المصنع الحالية."""
    return _shift_report(timezone.now())[0]



def _report_from_query(request):
    """التقرير اللي جاي في الرابط (?report=) — من سجل النشاط لما بنقف على حركة قديمة."""
    raw = (request.GET.get("report") or "").strip()
    if not raw.isdigit():
        return None
    return DcpReport.objects.filter(pk=int(raw)).first()



def _delivery_time(delivery):
    """وقت التسليم بالساعة والدقيقة — الوردية نفسها باينة في الهيدر."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'ص' if moment.hour < 12 else 'م'}"



def _delivery_saved_lines(report):
    """اللي اتسلّم في الوردية دي — بتتعرض فوق في شيت تسليم البجزات."""
    if report is None:
        return []
    return list(
        DeliveryLine.objects.filter(bag__isnull=False, delivery__report=report)
        .select_related(
            "bag__group", "bag__cycle", "bag__report", "bag__rc_reason", "bag__wc_reason",
            "bag__physical_cause", "bag__group__rc_reason", "bag__group__wc_reason",
            "delivery__report",
        )
        .order_by("-delivery__delivered_at", "pk")
    )



def _delivery_saved_sacks(report):
    """مجموعات الشكاير اللي اتسلّمت في الوردية دي — فوق في شيت تسليم الشكائر."""
    if report is None:
        return []
    return list(
        DeliveryLine.objects.filter(sack_group__isnull=False, delivery__report=report)
        .select_related(
            "sack_group__source_bag", "sack_group__source_bag__group",
            "sack_group__source_bag__cycle",
            "sack_group__source_bag__report", "sack_group__source_bag__rc_reason",
            "sack_group__source_bag__wc_reason", "sack_group__source_bag__physical_cause",
            "delivery__report",
        )
        .order_by("-delivery__delivered_at", "pk")
    )



def _delivery_list_rows(kind, report=None, limit=200):
    """سطور التسليم للقوايم اللي تحت الشيت: بجزات أو شكاير.

    الصف بيوري الطن ورقمه C والكمية ومين سلّم وامتى — نفس اللي شاشات
    «ما تم تسليمه» بتوريه، بس في قايمة تحت الشيت مباشرة.
    """
    if kind == "bag":
        qs = DeliveryLine.objects.filter(bag__isnull=False).select_related(
            "bag__cycle", "delivery__created_by", "delivery__report"
        )
    else:
        qs = DeliveryLine.objects.filter(sack_group__isnull=False).select_related(
            "sack_group__source_bag__cycle", "delivery__created_by", "delivery__report"
        )
    if report is not None:
        qs = qs.filter(delivery__report=report)
    qs = qs.order_by("-delivery__delivered_at", "pk")[:limit]
    rows = []
    for line in qs:
        delivery = line.delivery
        if kind == "bag":
            bag = line.bag
            tons = trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000"))
            qty, qty2 = f"{tons} {_t('طن')}", ""
        else:
            group = line.sack_group
            bag = group.source_bag
            qty = f"{group.sacks_count} {_t('شيكارة')}"
            qty2 = f"{sacks_tons(group.sacks_count, group.weight_per_sack_kg)} {_t('طن')}"
        moment = timezone.localtime(delivery.delivered_at) if timezone.is_aware(
            delivery.delivered_at
        ) else delivery.delivered_at
        rows.append({
            "number": bag.number,
            "code": bag.cycle.number if bag.cycle_id else "",
            "qty": qty,
            "qty2": qty2,
            "who": _person_name(delivery.created_by) if delivery.created_by_id else "—",
            "date": f"{moment:%d/%m/%Y}",
            "time": _delivery_time(delivery),
            "shift": delivery.report.code if delivery.report_id else "",
        })
    return rows



def _delivery_ton_rows(bags):
    """بيانات الشيت: نفس بيانات شيت التعبئة، وبزيادة باتش التعبئة لكل طن متعبّى."""
    rows = _ton_rows(bags)
    batches = dict(
        [
            (group.source_bag_id, group.batch_code)
            for group in SackGroup.objects.filter(source_bag__in=bags).select_related("instalment")
        ]
    )
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        if key in rows:
            rows[key]["batch"] = batches.get(bag.pk, "")
            # رقم الـ C في الشيت رقم بس — الحرف C مش جزء من الرقم.
            rows[key]["code"] = str(bag.cycle.number) if bag.cycle_id else ""
    return rows



def _bag_from_ton(number_text, code):
    """طن من رقمه + رقم الـ C. (البجزة، مشكلة) — من غير اسم الصف."""
    number_text = (number_text or "").strip()
    code = (code or "").strip()
    if not number_text:
        return None, ""
    if not number_text.isdigit():
        return None, "رقم الطن أرقام بس"
    # الرقم لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
    same_number = Bag.objects.filter(number=int(number_text))
    if code.isdigit():
        bag = (
            same_number.filter(cycle__number=int(code))
            .select_related("report", "group", "cycle")
            .first()
        )
        if bag is None:
            return None, f"الطن {number_text} مش موجود تحت رقم C {code}"
        return bag, ""
    matches = list(same_number.select_related("report", "group", "cycle")[:2])
    if not matches:
        return None, f"الطن {number_text} مش موجود في الدورة"
    if len(matches) > 1:
        return None, f"اكتب رقم C — الرقم {number_text} موجود في أكتر من دورة"
    return matches[0], ""



def _delivery_row_bag(post, index, default_code):
    """طن الصف: (البجزة، مشكلة). نفس قراءة رقم الطن + رقم الـ C في شيت التعبئة."""
    bag, problem = _bag_from_ton(
        post.get(f"row{index}_bag"),
        (post.get(f"row{index}_code") or "").strip() or default_code,
    )
    if problem:
        return None, f"الصف {index + 1}: {problem}"
    return bag, ""



def _delivery_row_indexes(post):
    return sorted({
        int(key.split("_")[0][3:])
        for key in post
        if key.startswith("row") and key.split("_")[0][3:].isdigit()
    })



def _delivery_bags_rows(post):
    """صفوف شيت تسليم البجزات: طن طن، ومفيش طن يتحرك مرتين.

    الطن يا يتعبّى شكاير يا يتسلّم بجزات، مش الاتنين.
    """
    default_code = (post.get("default_code") or "").strip()
    bags, problems, unavailable, seen = [], [], [], set()
    for index in _delivery_row_indexes(post):
        bag, problem = _delivery_row_bag(post, index, default_code)
        if problem:
            problems.append(problem)
            continue
        # رقم C الافتراضي بيملا الصفوف الفاضية كمان، فاللي مالهوش رقم طن بيتعدّى.
        if bag is None:
            continue
        if bag.pk in seen:
            problems.append(f"الصف {index + 1}: الطن {bag.number} مكتوب مرتين")
            continue
        seen.add(bag.pk)
        if SackGroup.objects.filter(source_bag=bag).exists():
            unavailable.append(f"{bag.number} (متعبّى شكاير — مينفعش يتسلّم بجزات)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (اتسلّم بجزات قبل كده)")
            continue
        bags.append(bag)
    return bags, problems, unavailable



def _delivery_sacks_rows(post):
    """صفوف شيت تسليم الشكائر: الشكاير المتعبّاة بس هي اللي بتتسلّم.

    رقم الطن بيتقري من سجل التعبئة، والباتش بييجي منه. طن مش متعبّى = مفيش تسليم.
    """
    default_code = (post.get("default_code") or "").strip()
    groups, problems, unavailable, seen = [], [], [], set()
    for index in _delivery_row_indexes(post):
        bag, problem = _delivery_row_bag(post, index, default_code)
        if problem:
            problems.append(problem)
            continue
        if bag is None:
            continue
        if bag.pk in seen:
            problems.append(f"الصف {index + 1}: الطن {bag.number} مكتوب مرتين")
            continue
        seen.add(bag.pk)
        group = SackGroup.objects.filter(source_bag=bag).select_related("source_bag").first()
        if group is None:
            unavailable.append(f"{bag.number} (لم يتم التعبئة)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (الطن اتسلّم بجزات قبل كده)")
            continue
        if DeliveryLine.objects.filter(sack_group=group).exists():
            unavailable.append(f"{bag.number} (الشكاير دي اتسلّمت قبل كده)")
            continue
        groups.append(group)
    return groups, problems, unavailable



def _delivery_post_problems_text(problems, row_problems, unavailable):
    """رسالة الرفض: مفيش حاجة اتحفظت، وكل سبب مكتوب."""
    text = "مفيش حاجة اتحفظت"
    if unavailable:
        text += " — مش متاحة: " + " · ".join(unavailable[:12])
    if row_problems:
        text += " — " + " · ".join(row_problems[:6])
    if problems:
        text += " — ناقص: " + " · ".join(problems)
    return text



@login_required(login_url="dcp:login")
def delivery_bags_entry(request):
    """تسليم البجزات: شيت زي تعبئة الشكاير، من غير عمود الباتش."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_bags"

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        bags, row_problems, unavailable = _delivery_bags_rows(request.POST)
        if row_problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], row_problems, unavailable))
            stash_post(request, "delivery", _row_messages(row_problems))
            return redirect(page)
        if not bags:
            messages.error(request, _t("مفيش صفوف فيها رقم طن."))
            return redirect(page)

        blocked = _shift_guard(request, bags)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        with transaction.atomic():
            _lock_delivery_tons([bag.pk for bag in bags])
            # إعادة الفحص تحت القفل: تعبئة أو تسليم متزامن مش هيخلي الطن يتحرك مرتين.
            packed_now = sorted(
                SackGroup.objects.filter(source_bag__in=bags).values_list("source_bag__number", flat=True)
            )
            if packed_now:
                messages.error(
                    request, _t("مفيش حاجة اتحفظت — أطنان اتعبّت شكاير: ") + "، ".join(str(n) for n in packed_now),
                )
                return redirect(page)
            delivered_now = sorted(
                DeliveryLine.objects.filter(bag__in=bags).values_list("bag__number", flat=True)
            )
            if delivered_now:
                messages.error(
                    request, _t("مفيش حاجة اتحفظت — أطنان اتسلّمت قبل كده: ") + "، ".join(str(n) for n in delivered_now),
                )
                return redirect(page)
            delivery = Delivery.objects.create(
                destination=DELIVERY_DESTINATIONS[0][0],
                broom_kg=DELIVERY_BROOM_KG,
                note="",
                created_by=request.user,
                report=report,
            )
            for bag in bags:
                DeliveryLine.objects.create(delivery=delivery, bag=bag)
        messages.success(
            request,
            _t("التسليم اتسجل: {n} طن").format(n=len(bags))
            + (_t(" على الوردية {code}.").format(code=report.code) if report is not None else "."),
        )
        return redirect(page)

    saved = _delivery_saved_lines(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_bags.html", {
        "posted": pop_post(request, "delivery"),
        "posted_rows": pop_post_rows(request, "delivery"),
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "list_kind": "bag",
        "shift_rows": _delivery_list_rows("bag", report),
        "all_rows": _delivery_list_rows("bag", None),
        # الشيت بيبدأ بقليل من الصفوف ويزيد لوحده مع كل طن بيتكتب — مفيش عدد ثابت.
        "blank_rows": list(range(len(saved), len(saved) + DELIVERY_START_ROWS)),
        "empty": not Bag.objects.exists(),
        "ton_json": json_for_script(_delivery_ton_rows(bags)),
    })



@login_required(login_url="dcp:login")
def delivery_sacks_entry(request):
    """تسليم الشكائر: نفس شيت تعبئة الشكاير، والباتش بيظهر لوحده من سجل التعبئة."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_sacks"

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        groups, row_problems, unavailable = _delivery_sacks_rows(request.POST)
        if row_problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], row_problems, unavailable))
            stash_post(request, "delivery", _row_messages(row_problems))
            return redirect(page)
        if not groups:
            messages.error(request, _t("مفيش صفوف فيها رقم طن."))
            stash_post(request, "delivery")
            return redirect(page)

        blocked = _shift_guard(request, [group.source_bag for group in groups])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        with transaction.atomic():
            _lock_delivery_tons([group.source_bag_id for group in groups])
            # إعادة الفحص تحت القفل: طن اتسلّم بجزات مش بيخرج شكاير، ومجموعة اتسلّمت مش بتتسلّم تاني.
            if DeliveryLine.objects.filter(bag_id__in=[group.source_bag_id for group in groups]).exists():
                messages.error(request, _t("الشكاير دي من أطنان اتسلّمت بجزات قبل كده."))
                return redirect(page)
            if DeliveryLine.objects.filter(sack_group__in=groups).exists():
                messages.error(request, _t("شكاير متسلّمة قبل كده."))
                return redirect(page)
            delivery = Delivery.objects.create(
                destination=DELIVERY_DESTINATIONS[0][0],
                broom_kg=DELIVERY_BROOM_KG,
                note="",
                created_by=request.user,
                report=report,
            )
            for group in groups:
                DeliveryLine.objects.create(delivery=delivery, sack_group=group)
        messages.success(
            request,
            _t("التسليم اتسجل: {n} طن شكاير").format(n=len(groups))
            + (_t(" على الوردية {code}.").format(code=report.code) if report is not None else "."),
        )
        return redirect(page)

    saved = _delivery_saved_sacks(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_sacks.html", {
        "posted": pop_post(request, "delivery"),
        "posted_rows": pop_post_rows(request, "delivery"),
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "list_kind": "sack",
        "shift_rows": _delivery_list_rows("sack", report),
        "all_rows": _delivery_list_rows("sack", None),
        # الشيت بيبدأ بقليل من الصفوف ويزيد لوحده مع كل طن بيتكتب — مفيش عدد ثابت.
        "blank_rows": list(range(len(saved), len(saved) + DELIVERY_START_ROWS)),
        "empty": not Bag.objects.exists(),
        "ton_json": json_for_script(_delivery_ton_rows(bags)),
    })



def _delivery_edit_note(can_edit, reason):
    """سطر واحد فوق الشيت بيقول التعديل مفتوح ولا مقفول."""
    return "" if can_edit else (reason or _t("التعديل مقفول."))



def _bag_for_edit(number_text, current_code):
    """طن في شيت التعديل: رقم الطن بس هو اللي بيتكتب، والباقي بيتبعه.

    رقم الـ C بتاع الصف بيفضل الأول؛ لو الرقم مش تحته وبس في دورة واحدة،
    بناخده منها ورقم الـ C بيتغيّر معاه.
    """
    number_text = (number_text or "").strip()
    if not number_text:
        return None, "رقم الطن فاضي"
    if not number_text.isdigit():
        return None, "رقم الطن أرقام بس"
    matches = list(
        Bag.objects.filter(number=int(number_text)).select_related("report", "group", "cycle")[:2]
    )
    if not matches:
        return None, f"الطن {number_text} مش موجود"
    code = str(current_code or "").strip()
    if code.isdigit():
        for bag in matches:
            if bag.cycle_id and str(bag.cycle.number) == code:
                return bag, ""
    if len(matches) > 1:
        return None, f"الطن {number_text} موجود تحت أكتر من رقم C"
    return matches[0], ""



def _delivery_bags_edit_plan(post, lines):
    """(اللي بيتشال، اللي بيتغيّر، مشاكل، مش متاح) — قراءة شيت تعديل البجزات."""
    deleted, moves, problems, unavailable, seen = [], [], [], [], set()
    for line in lines:
        if post.get(f"line{line.pk}_del"):
            deleted.append(line)
            continue
        # صف مش خارج مع الفورم خالص = مش متعدّل، مش صف غلط.
        if f"line{line.pk}_bag" not in post:
            continue
        bag, problem = _bag_for_edit(
            post.get(f"line{line.pk}_bag"),
            line.bag.cycle.number if line.bag.cycle_id else "",
        )
        if problem:
            problems.append(f"الطن {line.bag.number}: {problem}")
            continue
        if bag.pk == line.bag_id:
            continue
        if bag.pk in seen:
            problems.append(f"الطن {bag.number}: مكتوب في أكتر من سطر")
            continue
        if SackGroup.objects.filter(source_bag=bag).exists():
            unavailable.append(f"{bag.number} (متعبّى شكاير — مينفعش يتسلّم بجزات)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exclude(pk=line.pk).exists():
            unavailable.append(f"{bag.number} (اتسلّم بجزات قبل كده)")
            continue
        seen.add(bag.pk)
        moves.append((line, bag))
    return deleted, moves, problems, unavailable



def _delivery_sacks_edit_plan(post, lines):
    """(اللي بيتشال، اللي بيتغيّر، مشاكل، مش متاح) — قراءة شيت تعديل الشكاير."""
    deleted, moves, problems, unavailable, seen = [], [], [], [], set()
    for line in lines:
        if post.get(f"line{line.pk}_del"):
            deleted.append(line)
            continue
        if f"line{line.pk}_bag" not in post:
            continue
        current = line.sack_group.source_bag
        bag, problem = _bag_for_edit(
            post.get(f"line{line.pk}_bag"),
            current.cycle.number if current.cycle_id else "",
        )
        if problem:
            problems.append(f"الطن {current.number}: {problem}")
            continue
        if bag.pk == current.pk:
            continue
        if bag.pk in seen:
            problems.append(f"الطن {bag.number}: مكتوب في أكتر من سطر")
            continue
        group = SackGroup.objects.filter(source_bag=bag).first()
        if group is None:
            unavailable.append(f"{bag.number} (الطن مش متعبّى شكاير)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (الطن اتسلّم بجزات قبل كده)")
            continue
        if DeliveryLine.objects.filter(sack_group=group).exclude(pk=line.pk).exists():
            unavailable.append(f"{bag.number} (الشكاير دي اتسلّمت قبل كده)")
            continue
        seen.add(bag.pk)
        moves.append((line, group))
    return deleted, moves, problems, unavailable



def _delivery_edit_save(deleted, moves, field):
    """تنفيذ التعديل تحت قفل الأطنان. (عدد اللي اتغيّر، عدد اللي اتشال)."""
    bags = set()
    for line in deleted:
        if line.bag_id:
            bags.add(line.bag_id)
        elif line.sack_group_id:
            bags.add(line.sack_group.source_bag_id)
    for _line, target in moves:
        bags.add(target.pk if field == "bag" else target.source_bag_id)
    with transaction.atomic():
        _lock_delivery_tons(sorted(bags))
        deliveries = set()
        for line, target in moves:
            deliveries.add(line.delivery_id)
            setattr(line, field, target)
            line.save(update_fields=[field])
        for line in deleted:
            deliveries.add(line.delivery_id)
            line.delete()
        # تسليم بقى من غير سطور مش بيفضل معلّق في السجل.
        if deliveries:
            Delivery.objects.filter(pk__in=deliveries, lines__isnull=True).delete()
    return len(moves), len(deleted)



def _delivery_edit_result(request, changed, removed):
    """رسالة واحدة تقول اللي حصل بالظبط."""
    parts = []
    if changed:
        parts.append(f"اتعدّل {changed}")
    if removed:
        parts.append(f"اتشال {removed}")
    messages.success(request, _t("التسليم اتظبط") + ": " + " · ".join(parts) + ".")



@login_required(login_url="dcp:login")
def delivery_bags_edit(request):
    """تعديل تسليم البجزات: رقم الطن ورقم الـ C لسطر اتسلّم، أو شيله."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_bags_edit"
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason or _t("التعديل مقفول."))
            return redirect(page)
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        lines = _delivery_saved_lines(report)
        deleted, moves, problems, unavailable = _delivery_bags_edit_plan(request.POST, lines)
        if problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], problems, unavailable))
            return redirect(page)
        if not deleted and not moves:
            messages.error(request, _t("مفيش تعديل."))
            return redirect(page)

        blocked = _shift_guard(request, [target for _line, target in moves])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        changed, removed = _delivery_edit_save(deleted, moves, "bag")
        _delivery_edit_result(request, changed, removed)
        return redirect(page)

    saved = _delivery_saved_lines(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_bags_edit.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "edit_note": _delivery_edit_note(can_edit, cannot_reason),
        "empty": not Bag.objects.exists(),
        "ton_json": json_for_script(_delivery_ton_rows(bags)),
    })



@login_required(login_url="dcp:login")
def delivery_sacks_edit(request):
    """تعديل تسليم الشكاير: رقم الطن ورقم الـ C لسطر اتسلّم، أو شيله."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_sacks_edit"
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason or _t("التعديل مقفول."))
            return redirect(page)
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        lines = _delivery_saved_sacks(report)
        deleted, moves, problems, unavailable = _delivery_sacks_edit_plan(request.POST, lines)
        if problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], problems, unavailable))
            return redirect(page)
        if not deleted and not moves:
            messages.error(request, _t("مفيش تعديل."))
            return redirect(page)

        blocked = _shift_guard(request, [target.source_bag for _line, target in moves])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        changed, removed = _delivery_edit_save(deleted, moves, "sack_group")
        _delivery_edit_result(request, changed, removed)
        return redirect(page)

    saved = _delivery_saved_sacks(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_sacks_edit.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "edit_note": _delivery_edit_note(can_edit, cannot_reason),
        "empty": not Bag.objects.exists(),
        "ton_json": json_for_script(_delivery_ton_rows(bags)),
    })

