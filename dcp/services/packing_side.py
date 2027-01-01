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


def export_batches():
    """باتشات التصدير مع دفعاتها: الكود للعرض، ومعرّف الدفعة للحفظ لو الكود لواحد."""
    from dcp.models import PackingBatch

    by_code = {}
    for line in SalesInstalment.objects.filter(batch_no__gt="").select_related("notification"):
        code = (line.batch_no or "").strip()
        if not code:
            continue
        by_code[code] = None if code in by_code else line.pk
    for value in SalesNotification.objects.filter(kind=EXPORT).values_list("batch_no", flat=True):
        value = (value or "").strip()
        if value:
            by_code.setdefault(value, None)
    return [{"code": code, "instalment_id": by_code[code]} for code in sorted(by_code)]


def local_batches():
    """أكواد باتشات المحلي من لستة باتشات الشكاير."""
    from dcp.models import PackingBatch

    return [
        batch.code
        for batch in PackingBatch.objects.filter(kind=LOCAL).order_by("name", "number")
    ]


def change_ton(bag, group, side, batch, label=""):
    """يغيّر نوع الطن (محلي/تصدير) وباتشه. (تم؟، رسالة).

    نفس الدالة بتخدم الشاشة الجدول وأي مسار تاني، فمستحيل يختلفوا.
    """
    from dcp.models import DeliveryLine, LoadingLine

    from dcp.models import Preparation

    label = label or getattr(bag, "number", "")
    if group is None:
        return False, "مش متعبّى شكاير — مفيش بالة تتغيّر."
    prepared = (
        Preparation.objects.filter(bag=bag)
        .select_related("notification", "instalment")
        .first()
    )
    if prepared is not None:
        from dcp.services.preparation import prep_where

        where = prep_where(prepared)
        return False, (
            f"الطن {label}: متجهّز" + (f" في {where}" if where else "")
            + " — ما ينفعش يتغيّر نوعه أو باتشه. لازم يتشال من التجهيز الأول."
        )
    if DeliveryLine.objects.filter(sack_group=group).exists():
        return False, "البالة اتسلّمت — النوع والباتش ما بيتغيّروش بعد التسليم."
    if LoadingLine.objects.filter(bag=bag).exists():
        return False, "متحمّل قبل كده — ما ينفعش يتغيّر."
    if side not in (LOCAL, EXPORT):
        return False, "اختار النوع: محلي ولا تصدير."
    batch = (batch or "").strip()
    instalment = None
    if side == EXPORT:
        pairs = {item["code"]: item["instalment_id"] for item in export_batches()}
        if batch not in pairs:
            return False, f"الباتش {batch or '—'} مش من باتشات التصدير."
        if pairs[batch]:
            from dcp.models import SalesInstalment

            instalment = SalesInstalment.objects.filter(pk=pairs[batch]).first()
    else:
        if batch not in local_batches():
            return False, f"الباتش {batch or '—'} مش من باتشات المحلي."
    before_side = sacks_side(group)
    before_batch = group.batch_code
    group.side = side
    group.packing_batch = batch[:40]
    group.instalment = instalment
    group.save(update_fields=["side", "packing_batch", "instalment"])
    return True, (
        f"{SIDE_LABELS.get(before_side, '—')} · {before_batch or '—'} ← "
        f"{SIDE_LABELS[side]} · {batch or '—'}"
    )
