"""تقارير المصنع: الأرقام بتتحسب من السجلات نفسها، للوردية المختارة.

كل تقرير بيرجّع «بلوكات» — عنوان وأعمدة وصفوف ومجموع — عشان الشاشة والتصدير
(إكسل و PDF) ياخدوا نفس الحاجة بالظبط من مكان واحد. مفيش حساب تاني في العرض.
"""

from decimal import Decimal

from django.utils.translation import gettext as _t

from dcp.models import (
    Bag,
    CustomerReturn,
    DcpReport,
    Delivery,
    ExportBagsLoading,
    Loading,
    LoadingLine,
    LoadingSlip,
    PREPARATION_SECTIONS,
    Preparation,
    PROPERTIES,
    SackGroup,
    SampleGroup,
    WarehouseReturn,
    WarehouseWaste,
    trim_decimal,
)

ZERO = Decimal("0")
THOUSAND = Decimal("1000")


# ---------------------------------------------------------------- helpers

def _num(value):
    """رقم للعرض: من غير أصفار زيادة، و«0» لو فاضي."""
    if value is None:
        return "0"
    return trim_decimal(Decimal(value))


def _tons(kg):
    return Decimal(kg or 0) / THOUSAND


def _bag_tons(bag):
    return _tons(bag.weight_kg) if bag is not None else ZERO


def _sack_tons(group):
    return (Decimal(group.sacks_count or 0) * Decimal(group.weight_per_sack_kg or 0)) / THOUSAND


def _delivery_lines(delivery):
    """سطور التسليم: (اسم النوع، البجزة، الأطنان)."""
    rows = []
    for line in delivery.lines.all():
        if line.bag_id:
            rows.append((_t("بجزة"), line.bag, _bag_tons(line.bag)))
        elif line.sack_group_id:
            group = line.sack_group
            rows.append((_t("شكاير"), group.source_bag if group.source_bag_id else None,
                         _sack_tons(group)))
    return rows


def _delivery_tons(delivery):
    """أطنان التسليم بحساب عشري — مش جمع float."""
    return sum((tons for _kind, _bag, tons in _delivery_lines(delivery)), ZERO)


def _loading_tons(loading):
    """أطنان التحميل من سطوره بالعشري."""
    return sum((_bag_tons(line.bag) for line in loading.lines.all()), ZERO)


def _block(key, title, columns, rows, totals=(), empty=""):
    return {
        "key": key,
        "title": title,
        "columns": columns,
        "rows": rows,
        "totals": list(totals),
        "empty": empty,
    }


def _report_bags(report):
    if report is None:
        return []
    return list(
        Bag.objects.filter(report=report)
        .select_related("cycle", "batch", "group")
        .order_by("number", "pk")
    )


# ---------------------------------------------------------------- reports

def production_bags(report):
    """تقرير إنتاج البجزات: بجزات الوردية، أوزانها وتصنيفها، والمجموع."""
    bags = _report_bags(report)
    columns = [
        "#", _t("رقم البجزة"), _t("رقم C"), _t("السايلو"), _t("الوزن (طن)"),
        _t("التصنيف"), _t("الباتش"), "RC", "WC",
    ]
    rows = []
    for index, bag in enumerate(bags, start=1):
        rows.append([
            index,
            bag.number,
            bag.c_number if bag.c_number is not None else "—",
            bag.silo or "—",
            _num(_bag_tons(bag)),
            bag.classification or "—",
            bag.batch.code if bag.batch_id else "—",
            bag.rc_codes or "—",
            bag.wc_codes or "—",
        ])
    total_tons = sum((_bag_tons(bag) for bag in bags), ZERO)
    blocks = [_block(
        "bags", _t("البجزات"), columns, rows,
        [(_t("عدد البجزات"), len(bags)), (_t("إجمالي الأطنان"), _num(total_tons))],
        _t("مفيش بجزات مسجلة في الوردية دي."),
    )]

    per_class = {}
    for bag in bags:
        key = bag.classification or "—"
        count, tons = per_class.get(key, (0, ZERO))
        per_class[key] = (count + 1, tons + _bag_tons(bag))
    class_rows = [[key, count, _num(tons)] for key, (count, tons) in sorted(per_class.items())]
    blocks.append(_block(
        "classes", _t("التصنيف"),
        [_t("التصنيف"), _t("عدد البجزات"), _t("الأطنان")],
        class_rows, [], _t("مفيش تصنيف مسجل في الوردية دي."),
    ))
    return blocks


def sacks_delivery_prep(report):
    """تعبئة الشكاير والتسليمات والتجهيزات: تلات بلوكات بنفس الوردية."""
    groups = []
    if report is not None:
        groups = list(
            SackGroup.objects.filter(report=report)
            .select_related("source_bag", "source_bag__cycle")
            .order_by("opened_at", "pk")
        )
    columns = [
        "#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"), _t("عدد الشكاير"),
        _t("وزن الشيكارة (كجم)"), _t("الأطنان"), _t("باتش التعبئة"), _t("التصنيف"),
    ]
    rows = []
    for index, group in enumerate(groups, start=1):
        source = group.source_bag
        rows.append([
            index,
            source.number if source else "—",
            source.silo if source else "—",
            source.cycle.number if source is not None and source.cycle_id else "—",
            group.sacks_count or 0,
            _num(group.weight_per_sack_kg),
            _num(_sack_tons(group)),
            group.packing_batch or "—",
            group.classification or "—",
        ])
    sack_total = sum((_sack_tons(group) for group in groups), ZERO)
    sack_count = sum((group.sacks_count or 0 for group in groups), 0)
    blocks = [_block(
        "sacks", _t("تعبئة الشكاير"), columns, rows,
        [(_t("عدد المجموعات"), len(groups)), (_t("إجمالي الشكاير"), sack_count),
         (_t("إجمالي الأطنان"), _num(sack_total))],
        _t("مفيش تعبئة شكاير مسجلة في الوردية دي."),
    )]

    deliveries = []
    if report is not None:
        deliveries = list(
            Delivery.objects.filter(report=report)
            .select_related("customer")
            .prefetch_related("lines__bag__cycle", "lines__sack_group__source_bag__cycle")
            .order_by("delivered_at", "pk")
        )
    columns = [
        "#", _t("جهة التسليم"), _t("اللي اتسلّم"), _t("رقم البجزة"), _t("السايلو"),
        _t("رقم C"), _t("العميل"), _t("الوزن (طن)"), _t("الكنسة (طن)"), _t("الوقت"),
    ]
    rows = []
    index = 0
    for delivery in deliveries:
        lines = _delivery_lines(delivery)
        if not lines:
            index += 1
            rows.append([
                index, delivery.destination_label, "—", "—", "—", "—",
                delivery.customer.name if delivery.customer_id else "—",
                "0", _num(_tons(delivery.broom_kg)), _clock(delivery.delivered_at),
            ])
            continue
        for kind, bag, tons in lines:
            index += 1
            rows.append([
                index,
                delivery.destination_label,
                kind,
                bag.number if bag else "—",
                bag.silo if bag else "—",
                bag.cycle.number if bag is not None and bag.cycle_id else "—",
                delivery.customer.name if delivery.customer_id else "—",
                _num(tons),
                _num(_tons(delivery.broom_kg)),
                _clock(delivery.delivered_at),
            ])
    delivery_tons = sum((_delivery_tons(delivery) for delivery in deliveries), ZERO)
    broom_tons = sum((_tons(delivery.broom_kg) for delivery in deliveries), ZERO)
    blocks.append(_block(
        "deliveries", _t("التسليمات"), columns, rows,
        [(_t("عدد التسليمات"), len(deliveries)), (_t("إجمالي الأطنان"), _num(delivery_tons)),
         (_t("الكنسة (طن)"), _num(broom_tons))],
        _t("مفيش تسليم مسجل في الوردية دي."),
    ))

    preparations = []
    if report is not None:
        preparations = list(
            Preparation.objects.filter(report=report)
            .select_related("bag", "bag__cycle", "notification", "instalment")
            .order_by("prepared_at", "pk")
        )
    columns = [
        "#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"), _t("القسم"), _t("الإخطار"),
        "PI", _t("باتش التعبئة"), _t("عدد الشكاير"), _t("الوقت"),
    ]
    rows = []
    for index, prep in enumerate(preparations, start=1):
        bag = prep.bag
        rows.append([
            index,
            bag.number if bag else "—",
            bag.silo if bag else "—",
            bag.cycle.number if bag is not None and bag.cycle_id else "—",
            _t(dict(PREPARATION_SECTIONS).get(prep.section, "")) or (prep.section or "—"),
            prep.notification.number if prep.notification_id else "—",
            prep.instalment.pi if prep.instalment_id else "—",
            prep.packing_batch or "—",
            prep.sacks_count or 0,
            _clock(prep.prepared_at),
        ])
    prep_sacks = sum((prep.sacks_count or 0 for prep in preparations), 0)
    blocks.append(_block(
        "preparations", _t("التجهيز"), columns, rows,
        [(_t("عدد السطور"), len(preparations)), (_t("إجمالي الشكاير"), prep_sacks)],
        _t("مفيش تجهيز مسجل في الوردية دي."),
    ))
    return blocks


def quantities(report):
    """تقرير كميات: كل حركة في الوردية بعددها وأطنانها."""
    bags = _report_bags(report)
    bag_tons = sum((_bag_tons(bag) for bag in bags), ZERO)

    groups = []
    deliveries = []
    preparations = []
    loadings = []
    store_returns = []
    customer_returns = []
    wastes = []
    if report is not None:
        groups = list(SackGroup.objects.filter(report=report))
        deliveries = list(
            Delivery.objects.filter(report=report)
            .prefetch_related("lines__bag", "lines__sack_group__source_bag")
        )
        preparations = list(Preparation.objects.filter(report=report))
        loadings = list(
            Loading.objects.filter(report=report).prefetch_related("lines__bag")
        )
        store_returns = list(WarehouseReturn.objects.filter(report=report))
        customer_returns = list(CustomerReturn.objects.filter(report=report))
        wastes = list(WarehouseWaste.objects.filter(report=report))

    sack_tons = sum((_sack_tons(group) for group in groups), ZERO)
    delivery_tons = sum((_delivery_tons(delivery) for delivery in deliveries), ZERO)
    broom_tons = sum((_tons(delivery.broom_kg) for delivery in deliveries), ZERO)
    loading_tons = sum((_loading_tons(loading) for loading in loadings), ZERO)
    store_return_tons = sum(
        (Decimal(item.tons) if item.kind == "sack" else ZERO for item in store_returns), ZERO)
    customer_return_tons = sum((item.tons or ZERO for item in customer_returns), ZERO)
    waste_tons = sum((item.quantity or ZERO for item in wastes), ZERO)
    prepared_sacks = sum((prep.sacks_count or 0 for prep in preparations), 0)

    columns = [(_t("البند")), _t("العدد"), _t("الكمية (طن)")]
    rows = [
        [_t("إنتاج البجزات"), len(bags), _num(bag_tons)],
        [_t("تعبئة الشكاير"), len(groups), _num(sack_tons)],
        [_t("التجهيز"), prepared_sacks, "—"],
        [_t("التسليم للمخزن"), len(deliveries), _num(delivery_tons)],
        [_t("الكنسة"), "—", _num(broom_tons)],
        [_t("التحميل"), len(loadings), _num(loading_tons)],
        [_t("مرتجع من المخزن"), len(store_returns), _num(store_return_tons)],
        [_t("مرتجع من العملاء"), len(customer_returns), _num(customer_return_tons)],
        [_t("هادر المخزن"), len(wastes), _num(waste_tons)],
    ]
    in_total = bag_tons + sack_tons + broom_tons + store_return_tons + customer_return_tons
    out_total = delivery_tons + loading_tons + waste_tons
    blocks = [_block(
        "quantities", _t("الكميات"), columns, rows,
        [(_t("الداخل للوردية"), _num(in_total)), (_t("الخارج منها"), _num(out_total))],
        _t("مفيش كميات مسجلة في الوردية دي."),
    )]

    # تفصيل الهادر: المربع اللي اتسجلت فيه
    waste_rows = []
    for item in wastes:
        waste_rows.append([
            item.get_category_display(),
            item.get_kind_display(),
            item.sacks_count or 0,
            _num(item.quantity),
            item.numbers or "—",
        ])
    blocks.append(_block(
        "waste", _t("هادر المخزن"),
        [_t("المربع"), _t("النوع"), _t("عدد الشكاير"), _t("الكمية (طن)"), _t("الأرقام")],
        waste_rows, [], _t("مفيش هادر مسجل في الوردية دي."),
    ))
    return blocks


def day_analysis(report):
    """تحليل بيانات اليوم: كل ورديات اليوم، الكيمياء المتوسطة، وتوزيع التصنيف."""
    day = report.date if report is not None else None
    reports = []
    if day is not None:
        reports = list(
            DcpReport.objects.filter(date=day).order_by("shift_group", "shift_no", "pk")
        )
    columns = [
        _t("الوردية"), _t("البجزات"), _t("الأطنان"), _t("الشكاير (طن)"),
        _t("التسليم (طن)"), _t("التحميل (طن)"), _t("الكنسة (طن)"),
    ]
    rows = []
    totals = [0, ZERO, ZERO, ZERO, ZERO, ZERO]
    for item in reports:
        item_bags = _report_bags(item)
        item_bag_tons = sum((_bag_tons(bag) for bag in item_bags), ZERO)
        item_sacks = sum((_sack_tons(group) for group in SackGroup.objects.filter(report=item)), ZERO)
        item_deliveries = list(
            Delivery.objects.filter(report=item).prefetch_related(
                "lines__bag", "lines__sack_group__source_bag"))
        item_delivery_tons = sum((_delivery_tons(delivery) for delivery in item_deliveries), ZERO)
        item_broom = sum((_tons(delivery.broom_kg) for delivery in item_deliveries), ZERO)
        item_loadings = list(
            Loading.objects.filter(report=item).prefetch_related("lines__bag"))
        item_loading_tons = sum((_loading_tons(loading) for loading in item_loadings), ZERO)
        rows.append([
            item.code, len(item_bags), _num(item_bag_tons), _num(item_sacks),
            _num(item_delivery_tons), _num(item_loading_tons), _num(item_broom),
        ])
        totals[0] += len(item_bags)
        totals[1] += item_bag_tons
        totals[2] += item_sacks
        totals[3] += item_delivery_tons
        totals[4] += item_loading_tons
        totals[5] += item_broom
    blocks = [_block(
        "shifts", _t("الورديات"), columns, rows,
        [(_t("إجمالي البجزات"), totals[0]), (_t("إجمالي الأطنان"), _num(totals[1]))],
        _t("مفيش ورديات مسجلة في اليوم ده."),
    )]

    groups = []
    if day is not None:
        groups = list(SampleGroup.objects.filter(report__date=day))
    columns = [(_t("العنصر")), _t("المتوسط"), _t("الأقل"), _t("الأعلى"), _t("عدد العينات")]
    rows = []
    for code, label, unit in PROPERTIES:
        values = [group.values.get(code) for group in groups]
        values = [Decimal(value) for value in values if value is not None]
        if not values:
            rows.append([label, "—", "—", "—", 0])
            continue
        average = sum(values, ZERO) / Decimal(len(values))
        rows.append([
            label + (f" ({unit})" if unit else ""),
            _num(average), _num(min(values)), _num(max(values)), len(values),
        ])
    blocks.append(_block(
        "chemistry", _t("الكيمياء"), columns, rows, [],
        _t("مفيش عينات مسجلة في اليوم ده."),
    ))

    bags = []
    if day is not None:
        bags = list(Bag.objects.filter(report__date=day))
    per_class = {}
    for bag in bags:
        key = bag.classification or "—"
        count, tons = per_class.get(key, (0, ZERO))
        per_class[key] = (count + 1, tons + _bag_tons(bag))
    class_rows = [[key, count, _num(tons)] for key, (count, tons) in sorted(per_class.items())]
    blocks.append(_block(
        "classes", _t("التصنيف"),
        [_t("التصنيف"), _t("عدد البجزات"), _t("الأطنان")],
        class_rows, [], _t("مفيش بجزات مسجلة في اليوم ده."),
    ))
    return blocks


def loadings_bags_export(report, day):
    """تقرير بجزات تصدير: القوائم والحاويات — نفس أرقام الشاشة القديمة."""
    slips = list(
        ExportBagsLoading.objects.filter(section="bags_export")
        .select_related("notification", "instalment")
        .prefetch_related("containers")
        .order_by("created_at")
    )
    if report is not None:
        slips = [slip for slip in slips if slip.report_id == report.pk]
    elif day is not None:
        slips = [slip for slip in slips if slip.date == day]

    prepared = {}
    for prep in Preparation.objects.filter(
        section="bags_export", instalment_id__in=[slip.instalment_id for slip in slips]
    ).select_related("bag__cycle"):
        prepared.setdefault(prep.instalment_id, []).append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": _num(_bag_tons(prep.bag)),
            "batch": prep.packing_batch,
            "loaded": LoadingLine.objects.filter(bag=prep.bag).exists(),
        })

    bag_rows = []
    for slip in slips:
        for row in prepared.get(slip.instalment_id, []):
            bag_rows.append([
                len(bag_rows) + 1,
                slip.notification.number if slip.notification_id else "—",
                slip.instalment.pi if slip.instalment_id else "—",
                row["number"],
                row["cycle"] or "—",
                row["weight"],
                row["batch"] or "—",
                _t("محمّلة") if row["loaded"] else "—",
            ])

    container_rows = []
    for slip in slips:
        for container in slip.containers.all():
            container_rows.append([
                len(container_rows) + 1,
                slip.notification.number if slip.notification_id else "—",
                slip.instalment.pi if slip.instalment_id else "—",
                container.container_no or "—",
                container.container_no_2 or "—",
                trim_decimal(container.gross_wt or ZERO),
                trim_decimal(container.net_wt or ZERO),
            ])

    net_total = sum(
        ((container.net_wt or ZERO) for slip in slips for container in slip.containers.all()),
        ZERO,
    )
    container_total = sum(slip.containers_total for slip in slips)
    bags_total = len(bag_rows)
    totals = [
        (_t("عدد القوائم"), len(slips)),
        (_t("الحاويات"), container_total),
        (_t("البجزات"), bags_total),
        ("Net WT", trim_decimal(net_total)),
    ]
    return [
        _block(
            "slips", _t("البجزات المتجهّزة على الدفعة"),
            ["#", _t("الإخطار"), "PI", _t("رقم البجزة"), _t("رقم C"),
             _t("الوزن (طن)"), _t("باتش التعبئة"), _t("الحالة")],
            bag_rows, totals, _t("مفيش بجزات متجهّزة على الدفعة دي."),
        ),
        _block(
            "containers", _t("الحاويات"),
            ["#", _t("الإخطار"), "PI", _t("كونتينر 1"), _t("كونتينر 2"),
             "Gross WT", "Net WT"],
            container_rows, totals, _t("مفيش حاويات مسجلة في الوردية دي."),
        ),
    ]


BUILDERS = {
    "production-bags": production_bags,
    "sacks-delivery-prep": sacks_delivery_prep,
    "quantities": quantities,
    "day-analysis": day_analysis,
}


def _clock(moment):
    """وقت الحركة زي جداول البيانات المسجلة: 24 ساعة."""
    from django.utils import timezone

    return timezone.localtime(moment).strftime("%H:%M") if moment else "—"


def build(section, report, day=None):
    """بلوكات تقرير قسم، للوردية المختارة (أو ليوم كامل في تقرير التحميلات)."""
    if section == "loadings":
        return loadings_bags_export(report, day)
    builder = BUILDERS.get(section)
    if builder is None:
        return []
    return builder(report)
