"""قيم الحفظ المرفوض: الخانة ترجع باللي اتكتب فيها مش بالقيمة القديمة."""

from django import template

register = template.Library()


@register.filter
def cat(first, second):
    """تلزيق جزئين في التمبلت: 'group'|cat:pk|cat:'_MC'."""
    return f"{first}{second}"


@register.simple_tag
def pv(posted, name, default=""):
    """قيمة الخانة اللي اتكتبت في الحفظ المرفوض، وإلا القيمة الأصلية."""
    getter = getattr(posted, "get", None)
    if getter is None:
        return default
    value = getter(name)
    if value is None or value == "":
        return default
    return value
