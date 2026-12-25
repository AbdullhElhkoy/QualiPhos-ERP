"""returns_views: moved verbatim out of dcp/views.py."""

import re
from uuid import uuid4
from datetime import date
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t
from dcp import rotation
from dcp.models import Customer, CustomerReturn, CustomerReturnDisposal, CUSTOMER_RETURN_DISPOSALS, Delivery, DeliveryLine, LoadingLine, WarehouseReturn, DcpReport, trim_decimal
from .common_views import sacks_tons
from .delivery_views import _delivery_report, _delivery_time, _delivery_window_note, _lock_delivery_tons, _report_from_query


RETURN_SECTIONS = {"bags": "bag", "sacks": "sack"}



def return_section_url(section):
    """اسم الرابط بتاع القسم — بجزات ولا شكاير."""
    return "dcp:return_store_bags" if section == "bags" else "dcp:return_store_sacks"



def return_what(record):
    """نص الكمية في المرتجع: بجزة برقمها، أو طن شكاير."""
    if record.kind == "bag":
        return f"{_t('بجزة')} {record.ton_number}"
    return f"{record.tons} {_t('طن شكاير')}"



def _save_warehouse_return(request, line, kind, report=None, batch_key=""):
    """بيسجّل المرتجع ويشيل سطر التسليم في نفس القفل — التسليم بيتلغي فعلًا.

    المرتجع بيتحسب على الوردية اللي اتعمل فيها دلوقتي، مش على وردية التسليم
    الأصلية — عشان يظهر في «ما تم رجوعه» وسجل النشاط في وقته.
    """
    delivery = line.delivery
    user = request.user if getattr(request.user, "is_authenticated", False) else None
    with transaction.atomic():
        if kind == "bag":
            bag = line.bag
            _lock_delivery_tons([bag.pk])
            record = WarehouseReturn.objects.create(
                kind="bag",
                batch_key=batch_key,
                report=report if report is not None else delivery.report,
                delivery_at=delivery.delivered_at,
                ton_number=bag.number,
                c_number=(bag.c_number or bag.cycle.number) if bag.cycle_id else "",
                bag=bag,
                created_by=user,
            )
        else:
            group = line.sack_group
            bag = group.source_bag
            _lock_delivery_tons([bag.pk])
            record = WarehouseReturn.objects.create(
                kind="sack",
                batch_key=batch_key,
                report=report if report is not None else delivery.report,
                delivery_at=delivery.delivered_at,
                ton_number=bag.number,
                c_number=(bag.c_number or bag.cycle.number) if bag.cycle_id else "",
                batch=group.packing_batch,
                sacks_count=group.sacks_count,
                weight_per_sack_kg=group.weight_per_sack_kg,
                sack_group=group,
                created_by=user,
            )
        line.delete()
        # تسليم بقى من غير سطور مش بيفضل معلّق في السجل.
        Delivery.objects.filter(pk=delivery.pk, lines__isnull=True).delete()
    return record



@login_required(login_url="dcp:login")
def return_hub(request):
    """مرتجع المخزن: قسمين — بجزات وطن شكاير."""
    return render(request, "dcp/return_hub.html", {
        "returns": WarehouseReturn.objects.select_related("created_by")[:20],
        # مرتجع العملاء كمية مجرّدة — بتتعرض لوحدها، وما بتتخلطش بعدد البجزات.
        "customer_tons": trim_decimal(_customer_return_stock_tons()),
    })



def _ensure_delivery_report(request):
    """تقرير الوردية الحالية — بيتعمل لوحده زي شاشات الإدخال، عشان المرتجع يتحسب في ورديته."""
    shift = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=shift["date"],
        shift_no=shift["slot"],
        shift_group=shift["group"],
        defaults={"cycle_day": shift.get("cycle_day"), "created_by": request.user},
    )
    return report



def _return_tons(record):
    """وزن المرتجع بالطن — البجزة وزنها من البجزة، والشكاير عدد × وزن الشيكارة."""
    if record.kind == "sack":
        return (Decimal(record.sacks_count or 0) * Decimal(record.weight_per_sack_kg or 25)) / Decimal("1000")
    bag = record.bag
    if bag is not None and bag.weight_kg:
        return Decimal(bag.weight_kg) / Decimal("1000")
    return Decimal("1")



def _tons_text(value):
    """رقم الطن من غير أصفار زيادة: 1 و 1.5 و 0.75."""
    text = format(Decimal(value).normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text



def _return_line(kind, raw_pk):
    """سطر التسليم بالرقم، مع كل اللي بنحتاجه في الشاشة."""
    if not str(raw_pk).isdigit():
        return None
    return DeliveryLine.objects.filter(pk=int(raw_pk)).select_related(
        "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
    ).first()



def _return_line_problem(kind, line):
    """سبب رفض السطر — فاضي يعني ينفع يترجع."""
    if line is None:
        return _t("السطر مش موجود في التسليم.")
    if kind == "bag" and not line.bag_id:
        return _t("السطر ده مش بجزة.")
    if kind == "sack" and not line.sack_group_id:
        return _t("السطر ده مش شكاير.")
    bag = line.bag if kind == "bag" else line.sack_group.source_bag
    if LoadingLine.objects.filter(bag=bag).exists():
        return _t("الطن {number} اتحمّل — ما ينفعش يترجع.").format(number=bag.number)
    return ""



def _return_row(kind, line):
    """بيانات السطر اللي بتتعرض في شاشة التأكيد."""
    if kind == "bag":
        bag = line.bag
        return {
            "line": line.pk,
            "number": bag.number,
            "code": bag.cycle.number if bag.cycle_id else "",
            "batch": "",
            "tons": _tons_text(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
            "delivered": _delivered_label(line.delivery),
        }
    group = line.sack_group
    bag = group.source_bag
    return {
        "line": line.pk,
        "number": bag.number,
        "code": bag.cycle.number if bag.cycle_id else "",
        "batch": group.packing_batch,
        "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
        "delivered": _delivered_label(line.delivery),
    }



def _return_selection(kind, raw_lines, numbers_text=""):
    """المختار من القايمة أو من أرقام مكتوبة — بيرجّع (سطور، مشاكل، مجموع الأطنان)."""
    rows, problems, seen = [], [], set()

    def take(line, label):
        if line is None:
            problems.append(_t("الطن {number} مش في المخزن — مش متسلّم أو رجع قبل كده.").format(number=label))
            return
        if line.pk in seen:
            return
        seen.add(line.pk)
        problem = _return_line_problem(kind, line)
        if problem:
            problems.append(problem)
            return
        rows.append(_return_row(kind, line))

    for raw in raw_lines:
        if str(raw).strip():
            take(_return_line(kind, raw), str(raw).strip())

    numbers = [int(n) for n in re.findall(r"\d+", numbers_text or "")]
    for number in numbers:
        qs = DeliveryLine.objects.filter(bag__number=number) if kind == "bag" else \
            DeliveryLine.objects.filter(sack_group__source_bag__number=number)
        line = qs.select_related(
            "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
        ).first()
        take(line, number)

    total = sum((Decimal(row["tons"].replace(",", ".")) for row in rows), Decimal("0"))
    return rows, problems, total



RETURN_PAGE_SIZE = 100



def _return_stock_lines(kind, search=""):
    """المخزون اللي ينفع يترجع: اتسلّم للمخزن ولسه ما اتحمّلش — من أي وردية.

    التحميل بيتفحص على رقم الطن نفسه (سطر تحميل واحد لكل بجزة)، فسؤال
    «اتحمّل ولا لأ» ليه إجابة قاطعة من البجزة مش من التسليم.
    """
    if kind == "bag":
        lines = DeliveryLine.objects.filter(bag__isnull=False, bag__loading_line__isnull=True)
    else:
        lines = DeliveryLine.objects.filter(
            sack_group__isnull=False, sack_group__source_bag__loading_line__isnull=True
        )
    term = (search or "").strip()
    if term.isdigit():
        number = int(term)
        if kind == "bag":
            lines = lines.filter(Q(bag__number=number) | Q(bag__cycle__number=number))
        else:
            lines = lines.filter(
                Q(sack_group__source_bag__number=number)
                | Q(sack_group__source_bag__cycle__number=number)
                | Q(sack_group__packing_batch__iexact=term)
            )
    elif term:
        if kind == "bag":
            lines = lines.filter(bag__cycle__number__iexact=term)
        else:
            lines = lines.filter(
                Q(sack_group__packing_batch__iexact=term) | Q(sack_group__classification__iexact=term)
            )
    if kind == "bag":
        return lines.select_related("bag__cycle", "delivery__report").order_by("-delivery__delivered_at", "pk")
    return lines.select_related(
        "sack_group__source_bag__cycle", "delivery__report"
    ).order_by("-delivery__delivered_at", "pk")



def _delivered_label(delivery):
    """تاريخ ووردية التسليم الأصلي — الطن داخل المخزن امتى."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    shift_code = delivery.report.code if delivery.report_id else ""
    stamp = f"{moment:%d/%m/%Y}"
    return f"{stamp} · {shift_code}" if shift_code else stamp



@login_required(login_url="dcp:login")
def return_store_section(request, section):
    """قسم المرتجع: كل طن في المخزن لسه ما اتحمّلش جنبه زرار رجّع."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    if request.method == "POST" and report is None:
        report = _ensure_delivery_report(request)
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    search = (request.GET.get("q") or "").strip()

    if request.method == "POST":
        raw = (request.POST.get("line") or "").strip()
        line = None
        if raw.isdigit():
            line = DeliveryLine.objects.filter(pk=int(raw)).select_related(
                "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
            ).first()
        right_kind = line is not None and (
            (kind == "bag" and line.bag_id) or (kind == "sack" and line.sack_group_id)
        )
        if not right_kind:
            messages.error(request, _t("السطر ده مش موجود في التسليم — ما ينفعش يترجع."))
            return redirect(return_section_url(section))
        bag = line.bag if kind == "bag" else line.sack_group.source_bag
        if LoadingLine.objects.filter(bag=bag).exists():
            messages.error(
                request,
                _t("الطن {number} اتحمّل — ما ينفعش يترجع.").format(number=bag.number),
            )
            return redirect(return_section_url(section))
        if not can_edit:
            messages.error(request, cannot_reason or _t("المرتجع مقفول."))
            return redirect(return_section_url(section))
        record = _save_warehouse_return(request, line, kind, report)
        messages.success(request, _t("اتسجل مرتجع {what} — التسليم اتلغى.").format(what=return_what(record)))
        return redirect("dcp:return_done")

    lines = list(_return_stock_lines(kind, search)[:RETURN_PAGE_SIZE + 1])
    more = len(lines) > RETURN_PAGE_SIZE
    lines = lines[:RETURN_PAGE_SIZE]
    rows = []
    for line in lines:
        if kind == "bag":
            bag = line.bag
            rows.append({
                "line": line.pk, "number": bag.number,
                "code": bag.cycle.number if bag.cycle_id else "",
                "batch": "", "tons": "",
                "delivered": _delivered_label(line.delivery),
                "when": _delivery_time(line.delivery),
            })
        else:
            group = line.sack_group
            bag = group.source_bag
            rows.append({
                "line": line.pk, "number": bag.number,
                "code": bag.cycle.number if bag.cycle_id else "",
                "batch": group.packing_batch,
                "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
                "delivered": _delivered_label(line.delivery),
                "when": _delivery_time(line.delivery),
            })
    total = _return_stock_lines(kind, search).count()
    return render(request, "dcp/return_store.html", {
        "kind": kind,
        "section": section,
        "report": report,
        "shift": current,
        "rows": rows,
        "total": total,
        "more": more,
        "search": search,
        "page_size": RETURN_PAGE_SIZE,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })



@login_required(login_url="dcp:login")
def return_confirm(request, section):
    """تأكيد المرتجع: بنعرض بيانات كل طن مختار قبل ما يترجع."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    report = _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows, problems, total = _return_selection(
        kind, request.GET.getlist("line"), request.GET.get("numbers") or ""
    )
    if not rows and not problems:
        messages.error(request, _t("ما اخترتش حاجة — علّم على طن أو اكتب رقمه."))
        return redirect(return_section_url(section))
    return render(request, "dcp/return_confirm.html", {
        "kind": kind,
        "section": section,
        "shift": rotation.shift_at(timezone.now()),
        "rows": rows,
        "problems": problems,
        "total": _tons_text(total),
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })



@login_required(login_url="dcp:login")
def return_apply(request, section):
    """تنفيذ المرتجع لكل المختار مرة واحدة — يا كلهم يا ولا واحد."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    if request.method != "POST":
        return redirect(return_section_url(section))

    report = _delivery_report()
    if report is None:
        report = _ensure_delivery_report(request)
    can_edit, cannot_reason, _window = _delivery_window_note(request, report)
    rows, problems, total = _return_selection(kind, request.POST.getlist("line"))
    if problems:
        messages.error(request, _t("ما اترجعش حاجة: ") + " · ".join(problems))
        return redirect(return_section_url(section))
    if not rows:
        messages.error(request, _t("ما اخترتش حاجة — علّم على طن أو اكتب رقمه."))
        return redirect(return_section_url(section))
    if not can_edit:
        messages.error(request, cannot_reason or _t("المرتجع مقفول."))
        return redirect(return_section_url(section))

    batch_key = uuid4().hex[:12]
    try:
        with transaction.atomic():
            for row in rows:
                line = _return_line(kind, row["line"])
                problem = _return_line_problem(kind, line)
                if problem:
                    raise ValueError(problem)
                _save_warehouse_return(request, line, kind, report, batch_key=batch_key)
    except ValueError as error:
        messages.error(request, _t("ما اترجعش حاجة: ") + str(error))
        return redirect(return_section_url(section))

    messages.success(
        request,
        _t("اتسجل مرتجع {tons} طن ({count} سطر) — التسليمات اتلغت.").format(
            tons=_tons_text(total), count=len(rows)
        ),
    )
    target = reverse("dcp:return_done")
    if report is not None:
        target += f"?report={report.pk}"
    return redirect(f"{target}&batch={batch_key}#focus-batch-{batch_key}")



@login_required(login_url="dcp:login")
def return_done(request):
    """اللي رجع من المخزن في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    records = (
        WarehouseReturn.objects.filter(report=report).select_related("created_by")
        if report is not None else WarehouseReturn.objects.none()
    )
    rows = [
        {
            "pk": record.pk,
            "kind": record.get_kind_display(),
            "number": record.ton_number,
            "code": record.c_number,
            "batch": record.batch,
            "what": record.tons if record.kind == "sack" else "—",
            "delivered": record.delivery_at,
            "when": record.returned_at,
            "who": (record.created_by.get_full_name() or record.created_by.username) if record.created_by else "",
            "batch_key": record.batch_key,
        }
        for record in records
    ]
    return render(request, "dcp/return_done.html", {
        "report": report, "shift": current, "rows": rows,
    })



def _customer_return_form(request):
    """قيم فورم مرتجع العملاء زي ما المستخدم كتبها — عشان تفضل لو فيه خطأ."""
    return {
        "customer_name": (request.POST.get("customer_name") or "").strip(),
        "returned_on": (request.POST.get("returned_on") or "").strip(),
        "tons": (request.POST.get("tons") or "").strip(),
        "note": (request.POST.get("note") or "").strip(),
    }



def _customer_return_errors(values):
    """أخطاء الفورم — فاضية يعني ينفع يتسجل."""
    errors = []
    if not values["customer_name"]:
        errors.append(_t("اكتب اسم العميل."))
    if not values["returned_on"]:
        errors.append(_t("اختار تاريخ المرتجع."))
    else:
        try:
            date.fromisoformat(values["returned_on"])
        except ValueError:
            errors.append(_t("تاريخ المرتجع مش مفهوم."))
    raw = values["tons"].replace(",", ".")
    if not raw:
        errors.append(_t("اكتب الكمية بالطن."))
    else:
        try:
            tons = Decimal(raw)
        except InvalidOperation:
            errors.append(_t("الكمية لازم تكون رقم."))
        else:
            if tons <= 0:
                errors.append(_t("الكمية لازم تكون أكبر من صفر."))
    return errors



def _customer_return_stock_tons():
    """رصيد مرتجع العملاء: مجموع (الكمية − اللي اتصرف فيه) لكل السطور اللي ما اتمسحتش."""
    total = Decimal("0")
    rows = CustomerReturn.objects.filter(deleted_at__isnull=True).annotate(
        disposed=Sum("disposals__tons", filter=Q(disposals__deleted_at__isnull=True))
    )
    for record in rows:
        total += (record.tons or Decimal("0")) - (record.disposed or Decimal("0"))
    return total



CUSTOMER_RETURN_EDIT_ROLES = (
    "shift_head", "chemist", "supervisor",          # رئيس وردية / كميائي / مشرف
    "department_head", "manager", "admin",          # رئيس قسم / مدير / أدمن
)



CUSTOMER_RETURN_ANYONE_IN_SHIFT = True



def _customer_return_perm(request, record):
    """مين يعدّل أو يمسح مرتجع عميل: الكميائي أو المشرف أو رئيس الوردية (ورئيس القسم والمدير)، أو خلال الوردية."""
    user = request.user
    if not getattr(user, "is_authenticated", False):
        return False, _t("لازم تسجل دخول الأول.")
    if getattr(user, "is_superuser", False) or getattr(user, "role", "") in CUSTOMER_RETURN_EDIT_ROLES:
        return True, ""
    if CUSTOMER_RETURN_ANYONE_IN_SHIFT and record.report_id:
        return rotation.can_edit(user, record.report)
    return False, _t("التعديل والمسح للكميائي أو المشرف أو رئيس الوردية — أو خلال الوردية.")



def _customer_return_who(user):
    if user is None:
        return ""
    return user.get_full_name() or user.username



@login_required(login_url="dcp:login")
def customer_returns(request):
    """مرتجع من العملاء: كمية بالطن بس — بتدخل المخزن ككمية لحد ما يتسجل التصرف."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        values = _customer_return_form(request)
        errors = _customer_return_errors(values)
        if report is None and can_edit is False and not errors:
            report = _ensure_delivery_report(request)
            can_edit, cannot_reason, window = _delivery_window_note(request, report)
        if not errors and not can_edit:
            errors.append(cannot_reason or _t("المرتجع مقفول."))
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            customer = Customer.objects.filter(name__iexact=values["customer_name"]).first()
            record = CustomerReturn.objects.create(
                customer=customer,
                customer_name=customer.name if customer else values["customer_name"],
                returned_on=date.fromisoformat(values["returned_on"]),
                tons=Decimal(values["tons"].replace(",", ".")),
                note=values["note"],
                report=report,
                created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل مرتجع {tons} طن من {customer} — دخل رصيد المخزن ككمية.").format(
                    tons=trim_decimal(record.tons), customer=record.customer_name
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    records = list(
        CustomerReturn.objects.filter(deleted_at__isnull=True)
        .select_related("customer", "created_by", "report")
        .prefetch_related("disposals")
    )
    open_rows = []
    closed_rows = []
    for record in records:
        allowed, _why = _customer_return_perm(request, record)
        row = {
            "pk": record.pk,
            "customer": record.customer_name,
            "when": record.returned_on,
            "tons": trim_decimal(record.tons),
            "remaining": trim_decimal(record.remaining_tons),
            "note": record.note,
            "who": _customer_return_who(record.created_by),
            "created_at": record.created_at,
            "can_change": allowed,
            "edited": record.edited_at is not None,
        }
        if record.is_open:
            open_rows.append(row)
        else:
            closed_rows.append(row)
    return render(request, "dcp/customer_returns.html", {
        "shift": current,
        "report": report,
        "open_rows": open_rows,
        "closed_rows": closed_rows[:20],
        "stock_tons": trim_decimal(_customer_return_stock_tons()),
        "customers": Customer.objects.filter(is_active=True),
        "today": timezone.localdate().isoformat(),
        "values": _customer_return_form(request) if request.method == "POST" else {
            "customer_name": "", "returned_on": timezone.localdate().isoformat(), "tons": "", "note": "",
        },
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })



@login_required(login_url="dcp:login")
def customer_return_dispose(request, pk):
    """تسجيل التصرف في كمية من مرتجع العملاء — تصرف أو بيع أو تحميل."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده اتمسح — ما ينفعش يتصرف فيه."))
        return redirect("dcp:return_customers")
    report = _delivery_report()
    can_edit, cannot_reason = _customer_return_perm(request, record)
    window = _delivery_window_note(request, report)[2]
    remaining = record.remaining_tons

    if request.method == "POST":
        raw_tons = (request.POST.get("tons") or "").strip().replace(",", ".")
        kind = (request.POST.get("kind") or "dispose").strip()
        raw_day = (request.POST.get("disposed_on") or "").strip()
        note = (request.POST.get("note") or "").strip()
        errors = []
        if kind not in dict(CUSTOMER_RETURN_DISPOSALS):
            errors.append(_t("اختار نوع التصرف."))
        if not raw_tons:
            errors.append(_t("اكتب الكمية اللي اتصرف فيها."))
        else:
            try:
                tons = Decimal(raw_tons)
            except InvalidOperation:
                errors.append(_t("الكمية لازم تكون رقم."))
                tons = None
            if tons is not None:
                if tons <= 0:
                    errors.append(_t("الكمية لازم تكون أكبر من صفر."))
                elif tons > remaining:
                    errors.append(
                        _t("الباقي في المخزن {left} طن بس — ما ينفعش تصرف أكتر منه.").format(
                            left=trim_decimal(remaining)
                        )
                    )
        if not raw_day:
            errors.append(_t("اختار تاريخ التصرف."))
        else:
            try:
                disposed_on = date.fromisoformat(raw_day)
            except ValueError:
                errors.append(_t("تاريخ التصرف مش مفهوم."))
        if not can_edit:
            errors.append(cannot_reason or _t("المرتجع مقفول."))
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            CustomerReturnDisposal.objects.create(
                customer_return=record,
                kind=kind,
                tons=tons,
                disposed_on=disposed_on,
                note=note,
                created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل تصرف {tons} طن من مرتجع {customer} — الباقي {left} طن.").format(
                    tons=trim_decimal(tons),
                    customer=record.customer_name,
                    left=trim_decimal(record.remaining_tons),
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    return render(request, "dcp/customer_return_dispose.html", {
        "record": record,
        "remaining": trim_decimal(remaining),
        "kinds": CUSTOMER_RETURN_DISPOSALS,
        "today": timezone.localdate().isoformat(),
        "shift": rotation.shift_at(timezone.now()),
        "window": window,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "disposals": record.disposals.filter(deleted_at__isnull=True).select_related("created_by"),
    })



@login_required(login_url="dcp:login")
def customer_return_edit(request, pk):
    """تعديل مرتجع عميل اتسجل غلط — الكمية ما تنزلش تحت اللي اتصرف فيه."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده اتمسح — ما ينفعش يتعدل."))
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    disposed = record.disposed_tons

    if request.method == "POST":
        if not allowed:
            messages.error(request, why or _t("مش مسموح لك تعدّل المرتجع ده."))
            return redirect("dcp:return_customers")
        values = _customer_return_form(request)
        errors = _customer_return_errors(values)
        new_tons = None
        if not errors:
            new_tons = Decimal(values["tons"].replace(",", "."))
            if new_tons < disposed:
                errors.append(
                    _t("اتصرف في {disposed} طن من الكمية دي — ما ينفعش تخليها {tons} طن.").format(
                        disposed=trim_decimal(disposed), tons=trim_decimal(new_tons)
                    )
                )
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            customer = Customer.objects.filter(name__iexact=values["customer_name"]).first()
            record.customer = customer
            record.customer_name = customer.name if customer else values["customer_name"]
            record.returned_on = date.fromisoformat(values["returned_on"])
            record.tons = new_tons
            record.note = values["note"]
            record.edited_at = timezone.now()
            record.edited_by = request.user
            record.save(update_fields=[
                "customer", "customer_name", "returned_on", "tons", "note", "edited_at", "edited_by",
            ])
            messages.success(
                request,
                _t("اتعدّل مرتجع {customer} — الكمية بقت {tons} طن، والباقي {left} طن.").format(
                    customer=record.customer_name,
                    tons=trim_decimal(record.tons),
                    left=trim_decimal(record.remaining_tons),
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    return render(request, "dcp/customer_return_edit.html", {
        "record": record,
        "disposed": trim_decimal(disposed),
        "remaining": trim_decimal(record.remaining_tons),
        "customers": Customer.objects.filter(is_active=True),
        "values": {
            "customer_name": record.customer_name,
            "returned_on": record.returned_on.isoformat(),
            "tons": trim_decimal(record.tons),
            "note": record.note,
        } if request.method != "POST" else _customer_return_form(request),
        "can_change": allowed,
        "edit_reason": why,
        "shift": rotation.shift_at(timezone.now()),
    })



@login_required(login_url="dcp:login")
def customer_return_delete(request, pk):
    """مسح مرتجع عميل — بيتشال من الرصيد، وحركته تفضل في سجل النشاط."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if request.method != "POST":
        return redirect("dcp:return_customers")
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده متمسوح خلاص."))
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    if not allowed:
        messages.error(request, why or _t("مش مسموح لك تمسح المرتجع ده."))
        return redirect("dcp:return_customers")
    record.deleted_at = timezone.now()
    record.deleted_by = request.user
    record.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(
        request,
        _t("اتمسح مرتجع {customer} ({tons} طن) — خرج من رصيد المخزن.").format(
            customer=record.customer_name, tons=trim_decimal(record.tons)
        ),
    )
    return redirect("dcp:return_customers")



@login_required(login_url="dcp:login")
def customer_return_disposal_delete(request, pk):
    """مسح تصرف اتسجل غلط — الكمية ترجع للباقي في المخزن."""
    disposal = get_object_or_404(
        CustomerReturnDisposal.objects.select_related("customer_return__report", "customer_return"), pk=pk
    )
    record = disposal.customer_return
    if request.method != "POST":
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    if not allowed:
        messages.error(request, why or _t("مش مسموح لك تمسح التصرف ده."))
        return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")
    if disposal.deleted_at is not None:
        messages.error(request, _t("التصرف ده متمسوح خلاص."))
        return redirect(reverse("dcp:customer_return_dispose", args=[record.pk]))
    disposal.deleted_at = timezone.now()
    disposal.deleted_by = request.user
    disposal.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(
        request,
        _t("اتمسح تصرف {tons} طن — الباقي في المخزن {left} طن.").format(
            tons=trim_decimal(disposal.tons), left=trim_decimal(record.remaining_tons)
        ),
    )
    return redirect(reverse("dcp:customer_return_dispose", args=[record.pk]))

