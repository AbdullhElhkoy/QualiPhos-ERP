"""محرك التصنيف.

كل خاصية بتحكم لوحدها، وبعدها الترتيب بيحكم:
R، وبعده W، وبعده G+Y أو B، وبعده G أو Y.

قاعدة التركيب الوحيدة: لو Ca طلّع B و F طلّع W في نفس البجزة، النتيجة R.

الطبيعة (IM / OVER / COLOR) بيختارها الشخص، مش محسوبة: الكيمياء ممكن تبقى
مطابقة والبجزة تطلع W أو R، والسبب الفيزيائي بيتسجل زي الكيميائي.
"""

from decimal import Decimal

from dcp.class_rules import OP_LABELS, OPS, current, for_date


LEVEL_R = "R"
LEVEL_W = "W"
LEVEL_B = "B"
LEVEL_GY = "GY"
LEVEL_G = "G"
LEVEL_Y = "Y"
LEVEL_NONE = ""


def _num(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


NAMES = {"MC": "M.C", "P2O5": "P2O5", "CA": "Ca", "CL": "Cl", "F": "F", "BD": "B.D"}
RULES = [(code, None) for code in ("MC", "P2O5", "CA", "CL", "F", "BD")]


def apply_rules(code, value, height_cm, rows, limit, name=None):
    """أول صف ينطبق على الخاصية هو اللي بيحكم."""
    if value is None:
        return LEVEL_NONE, "من غير قيمة"
    name = name or NAMES.get(code, code)
    for prop, op, number, result in rows:
        if prop != code or not OPS[op](value, Decimal(number)):
            continue
        text = f"{name} {value} {OP_LABELS[op]} {number}"
        if result == "GH":
            result = LEVEL_Y if height_cm is not None and height_cm > limit else LEVEL_G
            text += f" — {result}"
        return result, text
    return LEVEL_NONE, f"{name} {value} — طبيعي"


def evaluate(values, height_cm=None, on_date=None, extra=None):
    """يرجّع (التصنيف, تفصيل كل خاصية).

    values: dict بمفاتيح MC, P2O5, F, CL, BD, CA
    on_date: تاريخ الإنتاج — القواعد السارية فيه هي اللي بتحكم.
    extra: عناصر التحليل الكيميائية المضافة {code: (الاسم, القيمة)} — من غير
    قاعدة على الخاصية مالهاش تأثير.
    """
    height = _num(height_cm)
    detail = {}
    levels = {}

    rows, limit, ca_f_is_red = for_date(on_date) if on_date is not None else current()
    for code, _unused in RULES:
        value = _num(values.get(code))
        level, text = apply_rules(code, value, height, rows, limit)
        levels[code] = level
        detail[code] = {"level": level, "text": text, "value": value}

    # العناصر المضافة: نفس القواعد، والاسم اسم العنصر اللي اتضاف.
    for code, (name, raw) in (extra or {}).items():
        value = _num(raw)
        level, text = apply_rules(code, value, height, rows, limit, name=name)
        levels[code] = level
        detail[code] = {"level": level, "text": text, "value": value}

    # قاعدة التركيب: Ca طلّع B و F طلّع W في نفس البجزة ← R
    combined = False
    if ca_f_is_red and levels.get("CA") == LEVEL_B and levels.get("F") == LEVEL_W:
        combined = True
        detail["combination"] = "Ca طلّع B و F طلّع W في نفس البجزة — النتيجة R"

    if combined or LEVEL_R in levels.values():
        result = LEVEL_R
    elif LEVEL_W in levels.values():
        result = LEVEL_W
    elif LEVEL_GY in levels.values():
        result = LEVEL_GY
    elif LEVEL_B in levels.values():
        result = LEVEL_B
    elif LEVEL_Y in levels.values():
        result = LEVEL_Y
    elif LEVEL_G in levels.values():
        result = LEVEL_G
    else:
        result = LEVEL_NONE

    return result, detail


# اختيار G أو Y في شاشة التصنيف بدل رقم الارتفاع: G يعني لحد 105، وY يعني فوق 105.


def height_for_pick(pick):
    pick = (pick or "").strip().upper()
    if pick not in ("G", "Y"):
        return None
    limit = current()[1]
    return limit if pick == "G" else limit + 5


def classify_bag(bag):
    """تصنيف البجزة من العينة الممثلة، بنفس ترتيب القفزان (أحمر ← أبيض ← كيمياء).

    القواعد السارية في تاريخ إنتاج البجزة هي اللي بتحكم، مش أحدث نسخة.
    """
    group = bag.group
    if group is None:
        return LEVEL_NONE

    height = height_for_pick(getattr(bag, "height_pick", "")) or bag.height_cm
    # عناصر التحليل المضافة: علامة R على عنصر فيزيائي لازم تبان هنا كمان،
    # مش على شاشة الإدخال بس.
    from dcp import items as item_tools

    extra_levels, extra_values = item_tools.bag_extra(bag)
    return final_classification(
        group.values, height,
        bag.im_mark, bag.over_mark, bag.color_mark,
        bag.classification_override or "",
        on_date=bag.report.date if bag.report_id else None,
        extra=extra_values, extra_levels=extra_levels,
    )


# اسم الخاصية القصير اللي بيتكتب في R-C و W-C
PROPERTY_SHORT = {
    "MC": "MC",
    "P2O5": "P2O5",
    "F": "F",
    "CL": "Cl",
    "BD": "B.D",
    "CA": "Ca",
}


def reasons_for(values, height_cm=None, extra=None):
    """R-C و W-C بيتحسبوا من الكيمياء: كل خاصية خرّجت البجزة أحمر أو أبيض
    بيتكتب اسمها، وأكتر من سبب بيتوصلوا بعلامة + من غير مسافة.
    """
    _result, detail = evaluate(values, height_cm, extra=extra)
    rc = []
    wc = []
    for code, _rule in RULES:
        level = detail.get(code, {}).get("level", "")
        if level == LEVEL_R:
            rc.append(PROPERTY_SHORT[code])
        elif level == LEVEL_W:
            wc.append(PROPERTY_SHORT[code])
    for code in (extra or {}):
        level = detail.get(code, {}).get("level", "")
        name = extra[code][0]
        if level == LEVEL_R:
            rc.append(name)
        elif level == LEVEL_W:
            wc.append(name)

    # قاعدة التركيب: Ca طلّع B و F طلّع W ← النتيجة R، والسببين الاتنين.
    if detail.get("combination"):
        if "Ca" not in rc:
            rc.append("Ca")
        if "F" not in rc:
            rc.append("F")
        wc = [code for code in wc if code != "F"]

    return "+".join(rc), "+".join(wc)


PHYSICAL_MARKS = (("im_mark", "IM"), ("over_mark", "OVER"), ("color_mark", "COLOR"))


def marks_choice(im="", over="", color=""):
    """علامات IM و OVER و COLOR: أي R بيخلي البجزة R، وإلا أي W بيخليها W."""
    marks = (im, over, color)
    if "R" in marks:
        return "R"
    if "W" in marks:
        return "W"
    return ""


def final_classification(values, height_cm=None, im="", over="", color="", override="",
                         on_date=None, extra=None, extra_levels=()):
    """ترتيب القفزان: أحمر، وبعده أبيض، وبعده اللون الكيميائي.

    أي سبب للاحمر (كيمياء أو علامة R على عنصر فيزيائي أو حكم طبيعة R) بيخلي
    البجزة R، ومفيش حاجة تلغيه. لو مفيش أحمر خالص، أي سبب للأبيض بيخليها W.
    غير كده اللون زي ما الكيمياء طلّعته.

    extra_levels: علامات العناصر الفيزيائية المضافة [(الاسم, العلامة)].
    """
    chemical, _detail = evaluate(values, height_cm, on_date, extra)
    override = (override or "").strip().upper()
    marks = [level for _label, level in extra_levels]
    if chemical == LEVEL_R or "R" in (im, over, color) or "R" in marks or override == LEVEL_R:
        return LEVEL_R
    if chemical == LEVEL_W or "W" in (im, over, color) or "W" in marks or override == LEVEL_W:
        return LEVEL_W
    return chemical


def white_locked(values, height_cm=None, im="", over="", color="", stored="", override=""):
    """طول ما البجزة حمرا — لأي سبب — مينفعش يتسجل عليها سبب أبيض.

    الأبيض بيرجع متاح لما سبب الأحمر يزول خالص (الكيمياء تبقى سليمة، مفيش
    علامة R، ومفيش حكم طبيعة R).

    stored: التصنيف المحفوظ، عشان البجزة اللي محفوظة R تفضل مقفولة لحد ما
    تتحسب من جديد وتطلع مش حمرا.
    """
    if final_classification(values, height_cm, im, over, color, override) == LEVEL_R:
        return True
    return (stored or "").strip().upper() == LEVEL_R


def compose_codes(values, height_cm=None, im="", over="", color="", extra=None, extra_levels=()):
    """R-C و W-C النهائيين: أسباب الكيمياء + علامات IM و OVER و COLOR.

    كل علامة R بتتضاف على R-C، وكل علامة W على W-C، متوصلة بـ +.
    والأسباب بتتبع التصنيف النهائي: صف R مالوش W-C، وصف W مالوش R-C.
    """
    classification = final_classification(
        values, height_cm, im, over, color, extra=extra, extra_levels=extra_levels)
    rc, wc = reasons_for(values, height_cm, extra)
    rc_parts = [p for p in rc.split("+") if p]
    wc_parts = [p for p in wc.split("+") if p]
    for value, name in ((im, "IM"), (over, "OVER"), (color, "COLOR")):
        if value == "R":
            rc_parts.append(name)
        elif value == "W":
            wc_parts.append(name)
    for label, level in extra_levels:
        if level == "R":
            rc_parts.append(label)
        elif level == "W":
            wc_parts.append(label)
    if classification == LEVEL_R:
        wc_parts = []
    elif classification == LEVEL_W:
        rc_parts = []
    return "+".join(rc_parts), "+".join(wc_parts)


def reason_required(classification):
    """R محتاج سبب أحمر، وW محتاج سبب أبيض. الطبيعة سبب مقبول للاتنين."""
    if classification == "R":
        return "R"
    if classification == "W":
        return "W"
    return ""


def missing_reasons(bag, classification):
    """اللي ناقص على البجزة، بالاسم، عشان رسالة الحفظ تقوله."""
    missing = []
    if not bag.silo:
        missing.append("السايلو")
    if bag.group is None:
        missing.append("العينة الممثلة")
    need = reason_required(classification)
    if need == "R" and not bag.rc_codes and not bag.rc_reason_id and not bag.physical_cause_id:
        missing.append("R-C")
    if need == "W" and not bag.wc_codes and not bag.wc_reason_id and not bag.physical_cause_id:
        missing.append("W-C")
    # الارتفاع مش مطلوب: بيظهر كاختيار G أو Y بس لما التحليل يطلع أصفر أو أخضر،
    # والافتراضي Y، فمش بيمنع أي حفظ.
    return missing
