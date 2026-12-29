"""قيم الحفظ المرفوض: الخانة ترجع باللي اتكتب فيها مش بالقيمة القديمة."""

from django import template

register = template.Library()


@register.filter
def cat(first, second):
    """تلزيق جزئين في التمبلت: 'group'|cat:pk|cat:'_MC'."""
    return f"{first}{second}"


def _first(posted, name):
    getter = getattr(posted, "get", None)
    if getter is None:
        return None
    value = getter(name)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    return value


@register.simple_tag
def pv(posted, name, default=""):
    """قيمة الخانة اللي اتكتبت في الحفظ المرفوض، وإلا القيمة الأصلية."""
    value = _first(posted, name)
    # الفاضي قيمة مقصودة: اللي مسح الخانة لازم تفضل ممسوحة بعد رفض الحفظ.
    return default if value is None else value


@register.simple_tag(takes_context=True)
def pvn(context, posted, name, default=""):
    """زي pv بس للخانات المتكررة (صفوف): بترجّع قيمة الخانة اللي بنفس ترتيبها."""
    getter = getattr(posted, "get", None)
    if getter is None:
        return default
    state = context.render_context.setdefault("dcp_pvn", {})
    index = state.get(name, 0)
    state[name] = index + 1
    values = getter(name) or []
    if isinstance(values, str):
        values = [values]
    if index < len(values) and values[index] is not None:
        return values[index]
    return default


@register.filter
def cell_of(cells, key):
    """قيمة خلية عنصر من قائمة (عنصر، قيمة) بمفتاح العنصر."""
    for item, value in cells or ():
        if item.pk == key:
            return value
    return None
