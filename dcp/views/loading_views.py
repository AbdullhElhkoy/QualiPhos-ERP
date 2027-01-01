"""loading_views: moved verbatim out of dcp/views.py."""

import re
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.utils.translation import gettext as _t
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from dcp.models import wasted_numbers, wasted_tons, BAG_CATEGORIES, LocalLoading, LocalLoadingRow, LOCAL_LOADING_KINDS, Customer, DeliveryLine, ExportBagsContainer, ExportBagsLoading, ExportTruck, Loading, LoadingLine, LoadingSlip, LoadingSlipLine, Preparation, Bag, SackGroup, SalesNotification, trim_decimal
from .common_views import json_for_script, stash_post, pop_post, _shift_guard, _shift_report, _shift_people, _person_name
from .delivery_views import _lock_delivery_tons


LOADING_SECTION_LIST = [
    ("bags-export", "بجزات تصدير"),
    ("sacks-export", "شكاير تصدير"),
    ("bulk-export", "بالك تصدير"),
    ("bags-local", "بجزات محلى"),
    ("bags-industrial", "بجزات صناعى"),
    ("sacks-local", "شكاير محلى"),
]



@login_required(login_url="dcp:login")
def loading_hub(request):
    """قائمة التحميل: الستة أقسام، كل واحد صفحة لوحده."""
    return render(request, "dcp/loading_hub.html", {"sections": [(key, _t(label)) for key, label in LOADING_SECTION_LIST]})




def _export_trucks_from_post(request):
    """عربيات قائمة التصدير من الفورم: رقم العربية ووزنها القائم والصافي.

    بترجّع (قائمة العربيات، رسالة المشكلة). العربية من غير رقم ولا وزن بتتخطى.
    """
    trucks = []
    cars = request.POST.getlist("truck_car")
    grosses = request.POST.getlist("truck_gross")
    nets = request.POST.getlist("truck_net")
    for index, car in enumerate(cars):
        car = (car or "").strip()
        gross = (grosses[index] if index < len(grosses) else "").strip()
        net = (nets[index] if index < len(nets) else "").strip()
        if not (car or gross or net):
            continue
        try:
            gross_value = Decimal(gross or "0")
            net_value = Decimal(net or "0")
        except InvalidOperation:
            return None, f"عربية {index + 1}: الأوزان أرقام بس."
        trucks.append({"car_number": car[:40], "gross": gross_value, "net": net_value})
    return trucks, None


BAGS_PER_CONTAINER_SHEET = 25


def _write_loading_sheet(report, instalment, notification, containers, premission_no, packing,
                         created_by, section="bags_export"):
    """بتكتب/بتحدّث ورقة التحميل (LoadingSlip) بحاوياتها وأرقام البجزات.

    التوزيع بالوزن: كل حاوية بتاخد من لستة التجهيز بالترتيب لحد وزنها الصافي،
    والبجزة الواحدة على حاوية واحدة بس.
    """
    from dcp import loading_alloc

    # الورقة بتتكتب بقسم الشاشة اللي حفظت: تجهيز نفس القسم، وورقة نفس القسم —
    # فحفظ شكاير ما بيمسّش ورقة البجزات ولا بياخد باتشها
    batch = ""
    prepared = Preparation.objects.filter(section=section, instalment=instalment).first()
    if prepared is not None:
        batch = prepared.packing_batch or ""

    sheet = LoadingSlip.objects.filter(
        section=section, instalment=instalment, report=report,
    ).order_by("-pk").first()
    if sheet is None:
        sheet = LoadingSlip(section=section, instalment=instalment, report=report)
    sheet.date = report.date if report is not None else timezone.localdate()
    sheet.notification = notification
    sheet.product = "DCP"
    sheet.country = (notification.country if notification is not None else "") or ""
    sheet.customer_name = (notification.customer_name if notification is not None else "") or ""
    sheet.dom_exp = "EXP"
    sheet.packing = packing or ""
    sheet.bn = batch or ""
    sheet.premission_no = premission_no or ""
    sheet.net_wt = sum((row.net_wt or Decimal("0") for row in containers), Decimal("0"))
    sheet.gross_wt = sum((row.gross_wt or Decimal("0") for row in containers), Decimal("0"))
    sheet.created_by = created_by
    sheet.save()

    sheet.containers.all().delete()
    for position, row in enumerate(containers):
        LoadingSlipLine.objects.create(
            slip=sheet, container_no=row.container_no or "",
            net_wt=row.net_wt or Decimal("0"),
            packing=getattr(row, "packing", "") or packing or "",
            bags_numbers=(
                " ".join(str(number) for number in loading_alloc.container_numbers(row))
                if section == "bags_export" else ""
            ),
            position=position,
        )
    return sheet


@login_required(login_url="dcp:login")
def loading_bags_export(request):
    """بجزات تصدير: الإخطار والـ PI بيجيبوا الدفعة والبجزات المتجهّزة، والحاويات بتتكتب."""
    page = reverse("dcp:loading_bags_export")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        pi = (request.POST.get("pi") or "").strip()
        notification = None
        instalment = None
        if not notice_no.isdigit():
            problems.append("رقم الإخطار مطلوب.")
        else:
            notification = SalesNotification.objects.filter(kind="export", number=int(notice_no)).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        trucks, truck_problem = _export_trucks_from_post(request)
        if truck_problem:
            problems.append(truck_problem)
        truck_count = len(trucks or [])

        containers = []
        touched_rows = False
        first_numbers = request.POST.getlist("row_container")
        second_numbers = request.POST.getlist("row_container2")
        truck_indexes = request.POST.getlist("row_truck")
        for index, container_no in enumerate(first_numbers):
            container_no = (container_no or "").strip()
            container_no_2 = (
                second_numbers[index] if index < len(second_numbers) else ""
            ).strip()
            gross = (request.POST.get("row_gross_%d" % index) or "").strip()
            net = (request.POST.get("row_net_%d" % index) or "").strip()
            if not (container_no or container_no_2 or gross or net):
                continue
            touched_rows = True
            if not container_no:
                problems.append(f"سطر {index + 1}: رقم الحاوية الأول مطلوب.")
                continue
            try:
                gross_value = Decimal(gross or "0")
                net_value = Decimal(net or "0")
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
                continue
            raw_truck = (truck_indexes[index] if index < len(truck_indexes) else "").strip()
            truck_index = int(raw_truck) if raw_truck.isdigit() else None
            if truck_index is not None and not (0 <= truck_index < truck_count):
                truck_index = None
            containers.append({
                "container_no": container_no,
                "container_no_2": container_no_2,
                "gross": gross_value,
                "net": net_value,
                "truck_index": truck_index,
                "packing": (request.POST.get("row_packing_%d" % index) or "").strip(),
            })
        if not containers and not touched_rows:
            problems.append("اكتب حاوية واحدة على الأقل برقمها ووزنها.")

        chemist = None
        premission_no = (request.POST.get("premission") or "").strip()
        packing_text = (request.POST.get("packing") or "").strip()
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            stash_post(request, "loading_bags_export")
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            slip = ExportBagsLoading.objects.create(
                section="bags_export",
                notification=notification,
                instalment=instalment,
                report=report,
                qc_specialist=request.user,
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
            )
            saved_trucks = []
            for position, truck in enumerate(trucks or []):
                saved_trucks.append(
                    ExportTruck.objects.create(
                        loading=slip,
                        car_number=truck["car_number"],
                        gross_wt=truck["gross"],
                        net_wt=truck["net"],
                        position=position,
                    )
                )
            saved_containers = []
            for position, container in enumerate(containers):
                index = container.get("truck_index")
                saved_containers.append(ExportBagsContainer.objects.create(
                    loading=slip,
                    truck=saved_trucks[index] if index is not None else None,
                    container_no=container["container_no"],
                    container_no_2=container["container_no_2"],
                    packing=container.get("packing", ""),
                    gross_wt=container["gross"],
                    net_wt=container["net"],
                    position=position,
                ))
            # ورقة التحميل بتتكتب مع الحفظ: نفس الأرقام اللي اتجهّزت، موزّعة على
            # الحاويات بالترتيب — عشان تطلع مطبوعة من غير إدخال تاني.
            from dcp import loading_alloc

            loading_alloc.allocate(slip)
            _write_loading_sheet(
                report=report, instalment=instalment, notification=notification,
                containers=saved_containers, premission_no=premission_no,
                packing=packing_text, created_by=request.user,
            )
        messages.success(
            request,
            _t("اتسجلت قائمة بجزات تصدير — إخطار {n} · PI {pi} · {c} حاوية.").format(
                n=notification.number, pi=instalment.pi,
                c=len(containers) + sum(1 for row in containers if row["container_no_2"]),
            ),
        )
        return redirect(page)

    loaded_bag_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    prepared = {}
    prepared_tons = {}
    for prep in Preparation.objects.filter(section="bags_export").select_related(
        "bag__cycle", "instalment"
    ):
        key = (prep.instalment.pi or "").strip().lower() if prep.instalment_id else ""
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        prepared_tons[prep.instalment_id] = prepared_tons.get(prep.instalment_id, Decimal("0")) + tons
        prepared.setdefault(key, []).append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "batch": prep.packing_batch,
            "loaded": prep.bag_id in loaded_bag_ids,
        })

    # الباقي بيتحسب على التحميل مش على التجهيز:
    # الباقي من الدفعة = كمية الدفعة − اللي اتحمّل منها فعلاً،
    # والباقي من الإخطار = كمية الطلبية − اللي اتحمّل منها.
    loaded_tons = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded_tons[row["instalment_id"]] = loaded_tons.get(row["instalment_id"], Decimal("0")) + tons

    notices = {}
    for notification in SalesNotification.objects.filter(kind="export").prefetch_related("instalments"):
        lines_out = []
        notice_loaded = Decimal("0")
        for line in notification.instalments.all():
            loaded = loaded_tons.get(line.pk, Decimal("0"))
            notice_loaded += loaded
            lines_out.append({
                "pi": line.pi,
                "batch": line.batch_no,
                "quantity": trim_decimal(line.quantity),
                "prepared": trim_decimal(prepared_tons.get(line.pk, Decimal("0"))),
                "loaded": trim_decimal(loaded),
                "remaining": trim_decimal(max(Decimal("0"), line.quantity - loaded)),
            })
        notice_total = notification.total_quantity or Decimal("0")
        notices[str(notification.number)] = {
            "total": trim_decimal(notice_total),
            "loaded": trim_decimal(notice_loaded),
            "remaining": trim_decimal(max(Decimal("0"), notice_total - notice_loaded)),
            "customer": notification.customer_name,
            "country": notification.country,
            "instalments": lines_out,
        }
    return render(request, "dcp/loading_bags_export.html", {
        "posted": pop_post(request, "loading_bags_export"),
        "section_name": _t(dict(LOADING_SECTION_LIST)["bags-export"]),
        "notice_json": json_for_script(notices),
        "prepared_json": json_for_script(prepared),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": ExportBagsLoading.objects.filter(section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")[:6],
    })



@login_required(login_url="dcp:login")
def loading_sacks_export(request):
    """شكاير تصدير: نفس شاشة بجزات التصدير بالظبط — الإخطار والـ PI بيجيبوا الدفعة والشكاير المتجهّزة.

    الفرق الوحيد إن المتجهّز هنا شكاير (قسم sacks_export) وعدد الشكاير بيتعرض مع كل طن.
    """
    page = reverse("dcp:loading_sacks_export")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        pi = (request.POST.get("pi") or "").strip()
        notification = None
        instalment = None
        if not notice_no.isdigit():
            problems.append("رقم الإخطار مطلوب.")
        else:
            notification = SalesNotification.objects.filter(kind="export", number=int(notice_no)).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        trucks, truck_problem = _export_trucks_from_post(request)
        if truck_problem:
            problems.append(truck_problem)
        truck_count = len(trucks or [])

        containers = []
        touched_rows = False
        first_numbers = request.POST.getlist("row_container")
        second_numbers = request.POST.getlist("row_container2")
        truck_indexes = request.POST.getlist("row_truck")
        for index, container_no in enumerate(first_numbers):
            container_no = (container_no or "").strip()
            container_no_2 = (
                second_numbers[index] if index < len(second_numbers) else ""
            ).strip()
            gross = (request.POST.get("row_gross_%d" % index) or "").strip()
            net = (request.POST.get("row_net_%d" % index) or "").strip()
            if not (container_no or container_no_2 or gross or net):
                continue
            touched_rows = True
            if not container_no:
                problems.append(f"سطر {index + 1}: رقم الحاوية الأول مطلوب.")
                continue
            try:
                gross_value = Decimal(gross or "0")
                net_value = Decimal(net or "0")
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
                continue
            raw_truck = (truck_indexes[index] if index < len(truck_indexes) else "").strip()
            truck_index = int(raw_truck) if raw_truck.isdigit() else None
            if truck_index is not None and not (0 <= truck_index < truck_count):
                truck_index = None
            containers.append({
                "container_no": container_no,
                "container_no_2": container_no_2,
                "gross": gross_value,
                "net": net_value,
                "truck_index": truck_index,
                "packing": (request.POST.get("row_packing_%d" % index) or "").strip(),
            })
        if not containers and not touched_rows:
            problems.append("اكتب حاوية واحدة على الأقل برقمها ووزنها.")

        chemist = None
        premission_no = (request.POST.get("premission") or "").strip()
        packing_text = (request.POST.get("packing") or "").strip()
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            stash_post(request, "loading_sacks_export")
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            slip = ExportBagsLoading.objects.create(
                section="sacks_export",
                notification=notification,
                instalment=instalment,
                report=report,
                qc_specialist=request.user,
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
            )
            saved_trucks = []
            for position, truck in enumerate(trucks or []):
                saved_trucks.append(
                    ExportTruck.objects.create(
                        loading=slip,
                        car_number=truck["car_number"],
                        gross_wt=truck["gross"],
                        net_wt=truck["net"],
                        position=position,
                    )
                )
            saved_containers = []
            for position, container in enumerate(containers):
                index = container.get("truck_index")
                saved_containers.append(ExportBagsContainer.objects.create(
                    loading=slip,
                    truck=saved_trucks[index] if index is not None else None,
                    container_no=container["container_no"],
                    container_no_2=container["container_no_2"],
                    packing=container.get("packing", ""),
                    gross_wt=container["gross"],
                    net_wt=container["net"],
                    position=position,
                ))
            # ورقة التحميل بتتكتب مع الحفظ: نفس الأرقام اللي اتجهّزت، موزّعة على
            # الحاويات بالترتيب — عشان تطلع مطبوعة من غير إدخال تاني.
            from dcp import loading_alloc

            loading_alloc.allocate(slip)
            _write_loading_sheet(
                report=report, instalment=instalment, notification=notification,
                containers=saved_containers, premission_no=premission_no,
                packing=packing_text, created_by=request.user, section="sacks_export",
            )
        messages.success(
            request,
            _t("اتسجلت قائمة شكاير تصدير — إخطار {n} · PI {pi} · {c} حاوية.").format(
                n=notification.number, pi=instalment.pi,
                c=len(containers) + sum(1 for row in containers if row["container_no_2"]),
            ),
        )
        return redirect(page)

    loaded_bag_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    prepared = {}
    prepared_tons = {}
    for prep in Preparation.objects.filter(section="sacks_export").select_related(
        "bag__cycle", "instalment"
    ):
        key = (prep.instalment.pi or "").strip().lower() if prep.instalment_id else ""
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        prepared_tons[prep.instalment_id] = prepared_tons.get(prep.instalment_id, Decimal("0")) + tons
        prepared.setdefault(key, []).append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "batch": prep.packing_batch,
            "sacks": prep.sacks_count,
            "loaded": prep.bag_id in loaded_bag_ids,
        })

    # الباقي بيتحسب على التحميل مش على التجهيز:
    # الباقي من الدفعة = كمية الدفعة − اللي اتحمّل منها فعلاً،
    # والباقي من الإخطار = كمية الطلبية − اللي اتحمّل منها.
    loaded_tons = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded_tons[row["instalment_id"]] = loaded_tons.get(row["instalment_id"], Decimal("0")) + tons

    notices = {}
    for notification in SalesNotification.objects.filter(kind="export").prefetch_related("instalments"):
        lines_out = []
        notice_loaded = Decimal("0")
        for line in notification.instalments.all():
            loaded = loaded_tons.get(line.pk, Decimal("0"))
            notice_loaded += loaded
            lines_out.append({
                "pi": line.pi,
                "batch": line.batch_no,
                "quantity": trim_decimal(line.quantity),
                "prepared": trim_decimal(prepared_tons.get(line.pk, Decimal("0"))),
                "loaded": trim_decimal(loaded),
                "remaining": trim_decimal(max(Decimal("0"), line.quantity - loaded)),
            })
        notice_total = notification.total_quantity or Decimal("0")
        notices[str(notification.number)] = {
            "total": trim_decimal(notice_total),
            "loaded": trim_decimal(notice_loaded),
            "remaining": trim_decimal(max(Decimal("0"), notice_total - notice_loaded)),
            "customer": notification.customer_name,
            "country": notification.country,
            "instalments": lines_out,
        }
    return render(request, "dcp/loading_sacks_export.html", {
        "posted": pop_post(request, "loading_sacks_export"),
        "section_name": _t(dict(LOADING_SECTION_LIST)["sacks-export"]),
        "notice_json": json_for_script(notices),
        "prepared_json": json_for_script(prepared),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": ExportBagsLoading.objects.filter(section="sacks_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")[:6],
    })



def _local_prepared(section):
    """الشكاير المتجهّزة في المخزن: تجهيز القسم ده، واللي اتحمّل منها بيتخصم.

    بيرجّع (صفوف، إجماليات): الصفوف للشيت، والإجماليات لرصيد المخزن —
    المتجهّز، اللي اتحمّل، والباقي اللي لسه ما اتحمّلش.
    """
    loaded_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    rows, total_tons, total_sacks, loaded_tons, loaded_sacks = [], Decimal("0"), 0, Decimal("0"), 0
    for prep in Preparation.objects.filter(section=section).select_related(
        "bag__cycle", "instalment", "notification"
    ).order_by("prepared_at"):
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        sacks = prep.sacks_count or 0
        loaded = prep.bag_id in loaded_ids
        total_tons += tons
        total_sacks += sacks
        if loaded:
            loaded_tons += tons
            loaded_sacks += sacks
        rows.append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "sacks": sacks,
            "batch": prep.packing_batch,
            "loaded": loaded,
        })
    totals = {
        "prepared_tons": trim_decimal(total_tons),
        "prepared_sacks": total_sacks,
        "loaded_tons": trim_decimal(loaded_tons),
        "loaded_sacks": loaded_sacks,
        "left_tons": trim_decimal(total_tons - loaded_tons),
        "left_sacks": total_sacks - loaded_sacks,
    }
    return rows, totals



def _lock_sacks_local_rows(request):
    """يقفل بالات الفرش وباتشات البالتات المجهزة اللي في الطلب، بترتيب الـ pk.

    بيتنادى قبل قراءة المتاح، فطلبين على نفس البالة بيتنفذوا واحد ورا التاني.
    """
    ids = set()
    pallets = [
        int(pick) for pick in request.POST.getlist("floor_pick") if (pick or "").strip().isdigit()
    ]
    if pallets:
        ids |= set(
            SackGroup.objects.filter(pallet_no__in=pallets).values_list("source_bag_id", flat=True)
        )
    batches = [(batch or "").strip() for batch in request.POST.getlist("pallet_batch")]
    batches = [batch for batch in batches if batch and batch != "—"]
    if batches:
        ids |= set(
            Preparation.objects.filter(section="sacks_local", packing_batch__in=batches)
            .values_list("bag_id", flat=True)
        )
    ids.discard(None)
    _lock_delivery_tons(sorted(ids))


def _floor_sacks():
    """الشكاير اللي لسه ما اتجهزتش: مجموعات شكاير في المخزن من غير سطر تجهيز لشكاير المحلي.

    الوحدة رقم البالته. اللي اتحمّل قبل كده بيتشال من القايمة، والتحميل بيتسجل
    بأرقام البالات على سطر التحميل.
    """
    # الشكاير اللي في المخزن = اللي دخلت بتسليم للمخزن (دورة الرقم: بجزة ← بالة ← تسليمات)
    in_store = set(
        DeliveryLine.objects.exclude(sack_group=None).values_list("sack_group_id", flat=True)
    )
    wasted = wasted_numbers()
    used = set(wasted)
    for row in LocalLoadingRow.objects.filter(loading__section="sacks_local").exclude(numbers=""):
        for part in row.numbers.split(","):
            part = part.strip()
            if part.isdigit():
                used.add(int(part))
    rows = []
    prepared_sacks = {}
    for prep in Preparation.objects.values("bag_id", "sacks_count"):
        prepared_sacks[prep["bag_id"]] = prepared_sacks.get(prep["bag_id"], 0) + (prep["sacks_count"] or 0)
    for group in SackGroup.objects.select_related("source_bag").order_by("opened_at"):
        if group.pk not in in_store:
            continue
        if group.pallet_no is None:
            continue
        if group.pallet_no in used:
            continue
        # الباقي مش المتجهّز: البالة اللي اتجهّز منها جزء، باقيها يفضل في قايمة الفرش
        left_sacks = (group.sacks_count or 0) - prepared_sacks.get(group.source_bag_id, 0)
        if left_sacks <= 0:
            continue
        tons = (Decimal(left_sacks) * (group.weight_per_sack_kg or Decimal("0"))) / Decimal("1000")
        rows.append({
            "pallet_no": group.pallet_no,
            "batch": group.packing_batch or "",
            "classification": (group.classification or "").strip() or "—",
            "sacks": left_sacks,
            "tons": trim_decimal(tons),
        })
    return rows


def _prepared_pallet_batches():
    """البالتات المجهزة: المتاح لكل باتش = اللي اتجهز ناقص اللي اتحمّل منه قبل كده."""
    prepared = {}
    per_sack = {
        group.source_bag_id: (group.weight_per_sack_kg or Decimal("25"))
        for group in SackGroup.objects.all()
    }
    for prep in Preparation.objects.filter(section="sacks_local").select_related("bag"):
        batch = (prep.packing_batch or "").strip() or "—"
        kg = per_sack.get(prep.bag_id, Decimal("25"))
        tons = (Decimal(prep.sacks_count or 0) * kg) / Decimal("1000")
        item = prepared.setdefault(batch, {"batch": batch, "tons": Decimal("0"), "sacks": 0})
        item["tons"] += tons
        item["sacks"] += prep.sacks_count or 0
    loaded = {}
    for row in LocalLoadingRow.objects.filter(
        loading__section="sacks_local", loading_type="بالتات",
    ):
        batch = (row.batch or "").strip() or "—"
        loaded[batch] = loaded.get(batch, Decimal("0")) + (row.quantity or Decimal("0"))
    out = []
    left_waste = wasted_tons()
    for batch, item in prepared.items():
        used = loaded.get(batch, Decimal("0"))
        left = item["tons"] - used
        # هادر الشكاير المجهزة بيتخصم من إجمالي المتاح (بترتيب الباتشات)
        if left_waste > 0 and left > 0:
            take = min(left, left_waste)
            left -= take
            left_waste -= take
        out.append({
            "batch": batch,
            "prepared_tons": trim_decimal(item["tons"]),
            "loaded_tons": trim_decimal(used),
            "available_tons": trim_decimal(max(left, Decimal("0"))),
            "sacks": item["sacks"],
        })
    return out


@login_required(login_url="dcp:login")
@transaction.atomic
def loading_sacks_local(request):
    """شكاير محلي: مربعين — تحميل فرش (أرقام لسه ما اتجهزتش، تتحمّل مباشرة)،
    وتحميل بالتات مجهزة (كمية من المتاح في كل باتش). العربية الواحدة تاخد النوعين.
    """
    page = reverse("dcp:loading_sacks_local")

    floor_rows = _floor_sacks()
    pallet_rows = _prepared_pallet_batches()

    def _page(form=None):
        """الصفحة كاملة. لو الحفظ اترفض، الاختيارات والكميات ترجع زي ما هي."""
        form = form or {}
        picked = set(form.get("picked") or [])
        quantities = form.get("qty") or {}
        for row in floor_rows:
            row["picked"] = int(row["pallet_no"]) in picked
        for row in pallet_rows:
            row["posted_qty"] = quantities.get(row["batch"], "")
        return render(request, "dcp/loading_sacks_local.html", {
        "section_name": _t(dict(LOADING_SECTION_LIST)["sacks-local"]),
        "customers": Customer.objects.filter(is_active=True).order_by("name"),
        "floor_rows": floor_rows,
        "pallet_rows": pallet_rows,
        "floor_tons": trim_decimal(sum((Decimal(str(row["tons"])) for row in floor_rows), Decimal("0"))),
        "pallet_tons": trim_decimal(sum((Decimal(str(row["available_tons"])) for row in pallet_rows), Decimal("0"))),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "form": form,
        "recent": LocalLoading.objects.filter(section="sacks_local").select_related(
            "customer", "qc_chemist"
        ).prefetch_related("rows")[:6],
        })

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        customer = None
        customer_id = (request.POST.get("customer") or "").strip()
        if customer_id:
            customer = Customer.objects.filter(pk=customer_id, is_active=True).first()
        if customer is None:
            problems.append("اسم العميل مطلوب.")

        rows = []

        # القفل قبل أي فحص: بالات الفرش وباتشات البالتات المجهزة اللي في الطلب.
        # طلبين على نفس البالة ما يعدّوش الاتنين.
        _lock_sacks_local_rows(request)

        # الفرش: أرقام بالات لسه ما اتجهزتش، وبتتحمّل زي ما هي
        floor_index = {row["pallet_no"]: row for row in _floor_sacks()}
        for pick in request.POST.getlist("floor_pick"):
            pick = (pick or "").strip()
            if not pick:
                continue
            if not pick.isdigit() or int(pick) not in floor_index:
                problems.append(f"البالة {pick} مش من الشكاير اللي لسه ما اتجهزتش.")
                continue
            item = floor_index[int(pick)]
            rows.append({
                "kind": "فرش",
                "batch": item["batch"],
                "numbers": str(item["pallet_no"]),
                "quantity": Decimal(str(item["tons"])),
            })

        # البالتات المجهزة: كمية مطلوبة من المتاح في كل باتش
        available = {row["batch"]: row for row in _prepared_pallet_batches()}
        batches = request.POST.getlist("pallet_batch")
        quantities = request.POST.getlist("pallet_qty")
        for index, batch in enumerate(batches):
            batch = (batch or "").strip()
            raw = (quantities[index] if index < len(quantities) else "").strip()
            if not raw:
                continue
            if batch not in available:
                problems.append(f"الباتش {batch} مش من البالتات المجهزة.")
                continue
            try:
                wanted = Decimal(raw)
            except InvalidOperation:
                problems.append(f"الباتش {batch}: الكمية أرقام بس.")
                continue
            if wanted <= 0:
                continue
            left = Decimal(str(available[batch]["available_tons"]))
            if wanted > left:
                problems.append(f"الباتش {batch}: المطلوب {trim_decimal(wanted)} طن والمتاح {trim_decimal(left)} طن.")
                continue
            rows.append({
                "kind": "بالتات",
                "batch": batch,
                "numbers": "",
                "quantity": wanted,
            })

        if not rows:
            problems.append("اختار شكاير فرش أو اكتب كمية من البالتات المجهزة.")

        chemist = None
        premission_no = (request.POST.get("premission") or "").strip()
        packing_text = (request.POST.get("packing") or "").strip()
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            quantities = {}
            for index, batch in enumerate(request.POST.getlist("pallet_batch")):
                raw = request.POST.getlist("pallet_qty")
                quantities[(batch or "").strip()] = (raw[index] if index < len(raw) else "").strip()
            return _page({
                "customer": customer_id,
                "qc_chemist": chemist_id,
                "car_number": (request.POST.get("car_number") or "").strip(),
                "note": (request.POST.get("note") or "").strip(),
                "picked": [int(p) for p in request.POST.getlist("floor_pick") if (p or "").strip().isdigit()],
                "qty": quantities,
            })

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="sacks_local",
                report=report,
                customer=customer,
                customer_name=customer.name,
                car_number=(request.POST.get("car_number") or "").strip()[:40],
                note=(request.POST.get("note") or "").strip()[:160],
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
                created_by=request.user,
            )
            for position, row in enumerate(rows):
                LocalLoadingRow.objects.create(
                    loading=loading,
                    loading_type=row["kind"],
                    batch=row["batch"][:40],
                    numbers=row["numbers"][:400],
                    quantity=row["quantity"],
                    net_wt=row["quantity"],
                    gross_wt=Decimal("0"),
                    position=position,
                )
        messages.success(
            request, _t("اتسجلت قائمة شكاير محلي — {a1} · {a2} سطر.").format(a1=customer.name, a2=len(rows)),
        )
        return redirect(page)

    return _page()


def _export_notice_options():
    """إخطارات التصدير لخانة الاختيار: الرقم والباتش والـ PIs اللي جواه."""
    options = []
    for notice in (
        SalesNotification.objects.filter(kind="export")
        .order_by("-number")
        .prefetch_related("instalments")
    ):
        pis = [(line.pi or "").strip() for line in notice.instalments.all()]
        options.append({
            "number": notice.number,
            "batch_no": (notice.batch_no or "").strip(),
            "pis": [pi for pi in pis if pi],
        })
    return options



def _loading_eligible_bags():
    """الأطنان المتاحة لتحميل بجزات محلي وبالك.

    الطن يبقى متاح لو: متسلّم كبجزات (له سطر تسليم بجزة)، ومش متحمّل قبل كده
    (مالوش سطر تحميل)، ومش متجهّز قبل كده كبجزة (مالوش تجهيز خالص).
    """
    delivered = DeliveryLine.objects.filter(bag__isnull=False).values_list("bag_id", flat=True)
    loaded = LoadingLine.objects.values_list("bag_id", flat=True)
    prepared = Preparation.objects.values_list("bag_id", flat=True)
    wasted_pallets = wasted_numbers(BAG_CATEGORIES)
    wasted_bags = set(
        SackGroup.objects.filter(pallet_no__in=wasted_pallets).values_list("source_bag_id", flat=True)
    ) if wasted_pallets else set()
    return (
        Bag.objects.filter(pk__in=list(delivered))
        .exclude(pk__in=list(loaded))
        .exclude(pk__in=list(prepared))
        .exclude(pk__in=list(wasted_bags))
        .select_related("cycle", "report", "batch")
        .order_by("-number")
    )



@login_required(login_url="dcp:login")
@transaction.atomic
def loading_bags_local(request):
    """تحميل بجزات محلي: بالأرقام — والطن لازم يكون متسلّم بجزات ومش متحمّل ولا متجهّز."""
    page = reverse("dcp:loading_bags_local")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        customer = None
        customer_id = (request.POST.get("customer") or "").strip()
        if customer_id:
            customer = Customer.objects.filter(pk=customer_id, is_active=True).first()
        if customer is None:
            problems.append("اسم العميل مطلوب.")

        numbers_text = request.POST.get("numbers") or ""
        wanted = list(
            Bag.objects.select_related("cycle").filter(
                number__in=[int(n) for n in re.findall(r"\d+", numbers_text)]
            )
        )
        # القفل قبل فحص «متحمّل قبل كده»، والفحص والكتابة في نفس الـ transaction.
        _lock_delivery_tons([bag.pk for bag in wanted])
        eligible = {bag.pk: bag for bag in _loading_eligible_bags()}
        missing, not_eligible = [], []
        found_numbers = {bag.number for bag in wanted}
        for number in [int(n) for n in re.findall(r"\d+", numbers_text)]:
            if number not in found_numbers:
                missing.append(number)
        chosen = []
        for bag in wanted:
            if bag.pk not in eligible:
                not_eligible.append(bag.number)
            else:
                chosen.append(bag)
        if not numbers_text.strip():
            problems.append("أرقام الطن مطلوبة.")
        if missing:
            problems.append("أرقام مش موجودة: " + "، ".join(str(n) for n in missing))
        if not_eligible:
            problems.append("أطنان مش متاحة للتحميل: " + "، ".join(str(n) for n in not_eligible))

        rows = []
        kinds = request.POST.getlist("row_kind")
        gross_list = request.POST.getlist("row_gross")
        net_list = request.POST.getlist("row_net")
        for index, kind in enumerate(kinds):
            kind = (kind or "").strip()
            gross = (gross_list[index] if index < len(gross_list) else "").strip()
            net = (net_list[index] if index < len(net_list) else "").strip()
            if not (gross or net):
                continue
            if kind not in dict(LOCAL_LOADING_KINDS):
                problems.append(f"سطر {index + 1}: اختار نوع التحميل (فرش أو بالتات).")
                continue
            try:
                rows.append({"kind": kind, "gross": Decimal(gross or "0"), "net": Decimal(net or "0")})
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
        if not rows:
            problems.append("اكتب وزن واحد على الأقل.")

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            stash_post(request, "loading_bags_local")
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="bags_local",
                report=report,
                customer=customer,
                customer_name=customer.name,
                car_number=(request.POST.get("car_number") or "").strip()[:40],
                # أرقام البجزات اللي اتحمّلت على العربية دي — بتتقرا من نفس
                # الأرقام اللي اتحمّلت فوق، عشان تظهر في البيانات المسجلة.
                numbers="، ".join(str(bag.number) for bag in chosen)[:400],
                qc_specialist_name=_person_name(request.user),
                created_by=request.user,
            )
            for position, row in enumerate(rows):
                LocalLoadingRow.objects.create(
                    loading=loading, loading_type=row["kind"], gross_wt=row["gross"],
                    net_wt=row["net"], position=position,
                )
            # الأطنان بتتعلّم محمّلة، فبتخرج من المتاح على طول.
            record = Loading.objects.create(
                report=report, customer=customer, loading_type="DOMESTIC",
                note=f"تحميل بجزات محلي — {len(chosen)} طن", created_by=request.user,
            )
            for bag in chosen:
                LoadingLine.objects.create(loading=record, bag=bag)
        messages.success(
            request, _t("اتسجل تحميل بجزات محلي — {a1} · {a2} طن.").format(a1=customer.name, a2=len(chosen)),
        )
        return redirect(page)

    eligible_rows = [
        {
            "number": bag.number,
            "cycle": bag.cycle.number if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "batch": bag.batch.code if bag.batch_id else "",
            "weight": trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
        }
        for bag in _loading_eligible_bags()
    ]
    return render(request, "dcp/loading_bags_local.html", {
        "posted": pop_post(request, "loading_bags_local"),
        "section_name": _t(dict(LOADING_SECTION_LIST)["bags-local"]),
        "customers": Customer.objects.filter(is_active=True).order_by("name"),
        "kinds": LOCAL_LOADING_KINDS,
        "eligible_json": json_for_script(eligible_rows),
        "eligible_count": len(eligible_rows),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": LocalLoading.objects.filter(section="bags_local").select_related(
            "customer"
        ).prefetch_related("rows")[:6],
    })



@login_required(login_url="dcp:login")
@transaction.atomic
def loading_bulk(request):
    """تحميل بالك: إخطار تصدير + أرقام الطن.

    الطن يبقى متاح بنفس القاعدة: متسلّم كبجزات، ومش متحمّل، ومش متجهّز قبل كده.
    """
    page = reverse("dcp:loading_bulk")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        notification = None
        if not notice_no.isdigit():
            problems.append("رقم إخطار التصدير مطلوب.")
        else:
            notification = SalesNotification.objects.filter(
                kind="export", number=int(notice_no)
            ).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")

        pi = (request.POST.get("pi") or "").strip()
        instalment = None
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        gross_rows = []
        for index, gross in enumerate(request.POST.getlist("row_gross")):
            gross = (gross or "").strip()
            if not gross:
                continue
            try:
                gross_rows.append(Decimal(gross))
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الوزن أرقام بس.")
        if not gross_rows:
            problems.append("اكتب Gross واحد على الأقل.")

        numbers_text = request.POST.get("numbers") or ""
        numbers = [int(n) for n in re.findall(r"\d+", numbers_text)]
        wanted = list(Bag.objects.select_related("cycle").filter(number__in=numbers))
        # القفل قبل فحص «متحمّل قبل كده»، والفحص والكتابة في نفس الـ transaction.
        _lock_delivery_tons([bag.pk for bag in wanted])
        eligible = {bag.pk: bag for bag in _loading_eligible_bags()}
        chosen, not_eligible = [], []
        for bag in wanted:
            if bag.pk in eligible:
                chosen.append(bag)
            else:
                not_eligible.append(bag.number)
        found = {bag.number for bag in Bag.objects.filter(number__in=numbers)}
        missing = [n for n in numbers if n not in found]
        if not numbers:
            problems.append("أرقام الطن مطلوبة.")
        if missing:
            problems.append("أرقام مش موجودة: " + "، ".join(str(n) for n in missing))
        if not_eligible:
            problems.append("أطنان مش متاحة للتحميل: " + "، ".join(str(n) for n in not_eligible))
        if notification is not None and instalment is not None:
            batch = (instalment.batch_no or notification.batch_no or "").strip()
            if batch:
                wrong = [bag.number for bag in chosen if (bag.batch.code if bag.batch_id else "") and (bag.batch.code if bag.batch_id else "") != batch]
                if wrong:
                    problems.append("أطنان باتشها مش باتش الإخطار: " + "، ".join(str(n) for n in wrong))

        if problems:
            messages.error(request, _t("ما اتحفظش — ") + " · ".join(problems))
            stash_post(request, "loading_bulk")
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="bulk_export",
                report=report,
                notification=notification,
                instalment=instalment,
                note=(
                    f"تحميل بالك — إخطار {notification.number} · PI {instalment.pi}"
                    f" · {len(chosen)} طن"
                ),
                qc_specialist_name=_person_name(request.user),
                created_by=request.user,
            )
            for position, gross in enumerate(gross_rows):
                LocalLoadingRow.objects.create(
                    loading=loading, loading_type="", gross_wt=gross, net_wt=Decimal("0"),
                    position=position,
                )
            record = Loading.objects.create(
                report=report, loading_type="EXPORT",
                note=f"تحميل بالك — إخطار {notification.number}", created_by=request.user,
            )
            for bag in chosen:
                LoadingLine.objects.create(loading=record, bag=bag)
        messages.success(
            request,
            _t("اتسجل تحميل بالك — إخطار {n} · PI {pi} · {c} طن.").format(
                n=notification.number, pi=instalment.pi, c=len(chosen),
            ),
        )
        return redirect(page)

    eligible_rows = [
        {
            "number": bag.number,
            "cycle": bag.cycle.number if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "batch": bag.batch.code if bag.batch_id else "",
            "weight": trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
        }
        for bag in _loading_eligible_bags()
    ]
    return render(request, "dcp/loading_bulk.html", {
        "posted": pop_post(request, "loading_bulk"),
        "section_name": _t(dict(LOADING_SECTION_LIST)["bulk-export"]),
        "notices": _export_notice_options(),
        "eligible_json": json_for_script(eligible_rows),
        "eligible_count": len(eligible_rows),
        "blank_rows": range(3),
        "recent": LocalLoading.objects.filter(section="bulk_export").select_related(
            "notification", "instalment"
        )[:6],
    })



@login_required(login_url="dcp:login")
def loading_section(request, section):
    """قسم تحميل: العنوان بس، لحد ما حقوله تتحدد."""
    name = _t(dict(LOADING_SECTION_LIST).get(section) or "")
    if name is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:loading")
    if section == "sacks-export":
        return redirect("dcp:loading_sacks_export")
    if section == "sacks-local":
        return redirect("dcp:loading_sacks_local")
    if section == "bags-local":
        return redirect("dcp:loading_bags_local")
    if section == "bulk-export":
        return redirect("dcp:loading_bulk")
    return render(request, "dcp/loading_section.html", {"section_name": name})

@login_required(login_url="dcp:login")
def loading_report(request, slip_id):
    """ورقة تحميل البجزات (Loading Report) بنفس شكل الفورم."""
    from dcp import loading_form

    slip = get_object_or_404(
        LoadingSlip.objects.select_related("notification", "instalment", "report")
        .prefetch_related("containers"),
        pk=slip_id,
    )
    return render(request, "dcp/loading_report_form.html", {
        "slip": slip,
        "form": loading_form.form_data(slip),
    })


@login_required(login_url="dcp:login")
def loading_report_pdf(request, slip_id):
    """نفس الورقة PDF — بنفس الأرقام والشكل."""
    from dcp import loading_form

    slip = get_object_or_404(
        LoadingSlip.objects.select_related("report").prefetch_related("containers"),
        pk=slip_id,
    )
    content = loading_form.render_pdf(loading_form.form_data(slip))
    response = HttpResponse(content, content_type="application/pdf")
    name = f"loading-report-{slip.pk}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


@login_required(login_url="dcp:login")
def loading_report_xlsx(request, slip_id):
    """نفس الورقة إكسل — من نفس الأرقام اللي على الشاشة."""
    from dcp import loading_form

    slip = get_object_or_404(
        LoadingSlip.objects.select_related("report").prefetch_related("containers"),
        pk=slip_id,
    )
    content = loading_form.render_xlsx(loading_form.form_data(slip))
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="loading-report-{slip.pk}.xlsx"'
    return response


def _shift_forms(report):
    """ورقة واحدة للوردية — كل حاوياتها في تقرير واحد."""
    from dcp import loading_form

    return [loading_form.shift_form(report)]


@login_required(login_url="dcp:login")
def loading_shift_report(request, report_id):
    """مستند تحميلات الوردية: كل الأنواع في ملف واحد، معاينة على الشاشة."""
    from dcp import loading_form
    from dcp.models import DcpReport

    report = get_object_or_404(DcpReport.objects.select_related(), pk=report_id)
    forms = _shift_forms(report)
    for index, form in enumerate(forms, start=1):
        form["page"] = f"page {index} of {len(forms)}"
    form = forms[0] if forms else None
    return render(request, "dcp/loading_shift_report.html", {
        "report": report,
        "form": form,
        "forms": forms,
        "count": len(form["blocks"]) if form else 0,
        "export_xlsx": reverse("dcp:loading_shift_report_xlsx", kwargs={"report_id": report.pk}),
        "export_pdf": reverse("dcp:loading_shift_report_pdf", kwargs={"report_id": report.pk}),
    })


@login_required(login_url="dcp:login")
def loading_shift_report_pdf(request, report_id):
    from dcp import loading_form
    from dcp.models import DcpReport

    report = get_object_or_404(DcpReport.objects.select_related(), pk=report_id)
    content = loading_form.render_document(_shift_forms(report), single_page=True)
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="loading-report-shift-{report.pk}.pdf"'
    return response


@login_required(login_url="dcp:login")
def loading_shift_report_xlsx(request, report_id):
    from dcp import loading_form
    from dcp.models import DcpReport

    report = get_object_or_404(DcpReport.objects.select_related(), pk=report_id)
    content = loading_form.render_document_xlsx(_shift_forms(report))
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="loading-report-shift-{report.pk}.xlsx"'
    return response
