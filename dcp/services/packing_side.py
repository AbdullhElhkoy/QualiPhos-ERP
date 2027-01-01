"""جهة تعبئة الشكاير: تصدير ولا محلي — تعريف واحد للشاشات وقواعد التجهيز.

شاشة بيانات الشكاير وقاعدة التجهيز لازم يقرروا النوع بنفس القاعدة، وإلا بالة
تظهر على شاشة وتتجهّز على التانية. التصدير هو اللي عليه دفعة أو باتش تصدير،
والباقي محلي.
"""

from django.db.models import Q

from dcp.models import SackGroup, SalesInstalment, SalesNotification

EXPORT = "export"
LOCAL = "local"

SIDE_LABELS = {EXPORT: "تصدير", LOCAL: "محلي"}


def export_batch_codes():
    """كل أكواد باتشات التصدير — حتى اللي خلص تحميلها.

    البالّة المحفوظة على باتش تصدير لازم تفضل معروفة على شاشة التصدير، حتى لو
    الدفعة اتسلّمت وخلصت.
    """
    codes = set()
    for value in SalesNotification.objects.filter(kind=EXPORT).values_list("batch_no", flat=True):
        value = (value or "").strip()
        if value:
            codes.add(value)
    for value in SalesInstalment.objects.values_list("batch_no", flat=True):
        value = (value or "").strip()
        if value:
            codes.add(value)
    return sorted(codes)


def export_filter(export_codes=None):
    """شرط «البالّة دي تصدير» على SackGroup.

    الجهة المكتوبة بالمفتاح بتحكم الأول، والبالّات القديمة اللي ملهاش جهة
    بتشتغل بالقاعدة المشتقة زي ما كانت.
    """
    codes = export_batch_codes() if export_codes is None else export_codes
    derived = Q(instalment__isnull=False) | Q(packing_batch__in=codes)
    return Q(side=EXPORT) | (Q(side="") & derived)


def sacks_side(group):
    """جهة البالة: التصدير هو اللي عليه دفعة أو باتش تصدير، والباقي محلي."""
    if group is None:
        return ""
    explicit = (group.side or "").strip()
    if explicit in (EXPORT, LOCAL):
        return explicit
    if group.instalment_id:
        return EXPORT
    code = (group.packing_batch or "").strip()
    return EXPORT if code and code in set(export_batch_codes()) else LOCAL


def ton_side(bag):
    """جهة الطن = جهة بالته.

    طن لسه ما اتفتحش شكاير مالوش جهة (بيرجّع فراغ)، فالقاعدة ما بتمنعهوش —
    ومش ممكن يتجهّز شكاير أصلاً من غير بالة.
    """
    group = SackGroup.objects.filter(source_bag=bag).first()
    return sacks_side(group) if group is not None else ""


def refusal(ton_label, side, wanted):
    """رسالة الرفض: بتسمّي الطن ونوعه واللي اتطلب."""
    return (
        f"الطن {ton_label}: متعبّى {SIDE_LABELS.get(side, side)} — "
        f"مينفعش يتجهّز {SIDE_LABELS.get(wanted, wanted)}."
    )
