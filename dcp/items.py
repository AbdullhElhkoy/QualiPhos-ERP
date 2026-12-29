"""عناصر التحليل على الشاشات: قراءة قيمها من الفورم، وحفظها، وعلاماتها في التصنيف.

الكيميائي بيتسجل على العينة الممثلة (SampleResult) والبجزة بتاخد قيمة عينتها،
والفيزيائي بيتسجل على البجزة (BagResult) بعلامة W أو R.
"""

from decimal import Decimal, InvalidOperation

from dcp.models import AnalysisItem, BagResult, SampleResult


def active_items(kind=None):
    """العناصر الشغالة، بالترتيب. الموقوف بيختفي من الإدخال وقيمه القديمة تفضل."""
    items = AnalysisItem.objects.filter(is_active=True)
    if kind is not None:
        items = items.filter(kind=kind)
    return list(items)


def chem_items():
    return active_items(AnalysisItem.CHEM)


def phys_items():
    return active_items(AnalysisItem.PHYS)


def field_name(owner, item):
    """اسم الخانة في الفورم: x_<معرّف العينة أو البجزة>_<معرّف العنصر>."""
    return f"x_{owner.pk}_{item.pk}"


def _number(raw):
    """(اتكتبت؟، القيمة). الفاضي = مفيش قيمة، واللي مش رقم = رفض."""
    raw = (raw or "").strip().replace("٫", ".")
    if not raw:
        return True, None
    try:
        value = Decimal(raw)
    except (InvalidOperation, ArithmeticError):
        return False, None
    if not value.is_finite():
        return False, None
    return True, value


def posted_values(post, owner, items):
    """قيم العناصر اللي اتبعتت من الشاشة لصاحب واحد (عينة أو بجزة).

    بيرجّع (dict بالمفتاح item.pk → (قيمة, علامة), مشاكل). الخانة اللي مش في
    الفورم بتتساب زي ما هي، والخانة اللي فيها كلام مش رقم بتترفض بالاسم.
    """
    values, problems = {}, []
    for item in items:
        key = field_name(owner, item)
        if key not in post:
            continue
        raw = post.get(key)
        if item.kind == AnalysisItem.PHYS:
            level = (raw or "").strip().upper()
            if level not in ("", "W", "R"):
                problems.append(item.label)
                continue
            values[item.pk] = (None, level)
        else:
            ok, value = _number(raw)
            if not ok:
                problems.append(item.label)
                continue
            values[item.pk] = (value, "")
    return values, problems


def save_sample_values(sample, items, values):
    """حفظ قيم العناصر الكيميائية على العينة."""
    for item in items:
        if item.pk not in values:
            continue
        value, _level = values[item.pk]
        SampleResult.objects.update_or_create(
            sample=sample, item=item, defaults={"value": value})


def save_bag_values(bag, items, values):
    """حفظ قيم العناصر على البجزة (الفيزيائي علامة W/R)."""
    for item in items:
        if item.pk not in values:
            continue
        value, level = values[item.pk]
        BagResult.objects.update_or_create(
            bag=bag, item=item, defaults={"value": value, "level": level})


def bag_levels(bags):
    """علامات العناصر الفيزيائية المحفوظة: {bag_id: {item_id: العلامة}}."""
    from collections import defaultdict

    levels = defaultdict(dict)
    rows = (
        BagResult.objects
        .filter(bag__in=list(bags), item__kind=AnalysisItem.PHYS)
        .exclude(level="")
        .select_related("item")
        .order_by("item__position", "item__pk")
    )
    for row in rows:
        levels[row.bag_id][row.item_id] = row.level
    return levels


def sample_values(samples):
    """قيم العناصر الكيميائية على العينات: {sample_id: {item_id: قيمة}}."""
    from collections import defaultdict

    values = defaultdict(dict)
    rows = (
        SampleResult.objects
        .filter(sample__in=list(samples), item__kind=AnalysisItem.CHEM)
        .select_related("item")
    )
    for row in rows:
        values[row.sample_id][row.item_id] = row.value
    return values


def bag_values(bags):
    """قيم العناصر المحفوظة على البجزات: {bag_id: {item_id: (قيمة, علامة)}}."""
    from collections import defaultdict

    values = defaultdict(dict)
    rows = BagResult.objects.filter(bag__in=list(bags)).select_related("item")
    for row in rows:
        values[row.bag_id][row.item_id] = (row.value, row.level)
    return values


def bag_extra(bag):
    """علامات العناصر الفيزيائية وقيم الكيميائية المحفوظة لبجزة واحدة.

    بترجّع ([(الاسم, العلامة)], {الكود: (الاسم, القيمة)}) — التصنيف اللي
    بيتحسب بره شاشة الإدخال (عرض محفوظ، إعادة تصنيف بعد تعديل العينة)
    لازم يشوف نفس العناصر، وإلا علامة R على عنصر فيزيائي بتضيع.
    """
    levels = []
    rows = (
        BagResult.objects
        .filter(bag=bag, item__kind=AnalysisItem.PHYS)
        .select_related("item")
        .order_by("item__position", "item__pk")
    )
    for row in rows:
        if row.level:
            levels.append((row.item.label or row.item.code, row.level))
    extra = {}
    if bag.group_id:
        samples = (
            SampleResult.objects
            .filter(sample_id=bag.group_id, item__kind=AnalysisItem.CHEM)
            .select_related("item")
        )
        for row in samples:
            if row.value is not None:
                extra[row.item.code] = (row.item.label or row.item.code, row.value)
    return levels, extra


def read_report(post, report):
    """قيم العناصر اللي اتكتبت في شاشة التصنيف لتقرير كامل.

    بيرجّع (قيم العينات, قيم البجزات, المشاكل). مفيش أي كتابة هنا — الحفظ
    بيحصل جوه نفس الـtransaction اللي بيحفظ التصنيف.
    """
    chem, phys = chem_items(), phys_items()
    sample_values, bag_values_, problems = {}, {}, []
    if chem:
        for group in report.groups.all():
            values, bad = posted_values(post, group, chem)
            for label in bad:
                problems.append(f"العينة {group.code}: {label} مش رقم")
            if values:
                sample_values[group] = values
    if phys:
        for bag in report.bags.all():
            values, bad = posted_values(post, bag, phys)
            for label in bad:
                problems.append(f"البجزة {bag.number}: {label} لازم W أو R")
            if values:
                bag_values_[bag] = values
    return sample_values, bag_values_, problems


def save_report(sample_values, bag_values_):
    """حفظ قيم العناصر — بيتنادى جوه نفس الـtransaction قبل التصنيف."""
    chem, phys = chem_items(), phys_items()
    for group, values in sample_values.items():
        save_sample_values(group, chem, values)
    for bag, values in bag_values_.items():
        save_bag_values(bag, phys, values)


def levels_of(values, items):
    """علامات العناصر الفيزيائية من القيم اللي في الفورم: [(الاسم, العلامة)]."""
    levels = []
    for item in items:
        if item.pk in values:
            _value, level = values[item.pk]
            if level:
                levels.append((item.label, level))
    return levels


def sample_extra(values, items):
    """قيم العناصر الكيميائية من الفورم: {code: (الاسم, القيمة)} لقواعد التصنيف."""
    extra = {}
    for item in items:
        if item.pk in values:
            value, _level = values[item.pk]
            if value is not None:
                extra[item.code] = (item.label, value)
    return extra


def column_headers():
    """رؤوس أعمدة عناصر التحليل في الشيتات: الكيميائي، وبعده الفيزيائي."""
    chem, phys = chem_items(), phys_items()
    return [item.label or item.code for item in chem] + [item.label or item.code for item in phys]


def sheet_cells(bag, sample_map=None, bag_map=None):
    """قيم العناصر لصف واحد: الكيميائي رقم (من البجزة أو عينتها)، والفيزيائي W/R."""
    chem, phys = chem_items(), phys_items()
    sample_map = sample_map or {}
    bag_map = bag_map or {}
    own = bag_map.get(bag.pk, {})
    from_sample = sample_map.get(bag.group_id, {}) if bag.group_id else {}
    cells = []
    for item in chem:
        value = own.get(item.pk, (None, ""))[0]
        if value is None:
            value = from_sample.get(item.pk)
        cells.append("" if value is None else str(value))
    for item in phys:
        cells.append(own.get(item.pk, (None, ""))[1] or "")
    return cells


def sheet_maps(bags):
    """خرايط قيم العناصر لدفعة بجزات مرة واحدة."""
    groups = [bag.group for bag in bags if bag.group_id]
    return sample_values(groups), bag_values(bags)
