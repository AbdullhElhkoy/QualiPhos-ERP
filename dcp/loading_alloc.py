"""توزيع البجزات المتجهزة على حاويات التحميل بالوزن.

القاعدة (من صاحب المصنع): كل التصدير بيتجهّز قبل التحميل، ففيه لستة مرتّبة من
أرقام البجزات المتجهزة. الحاوية بتاخد أول كام طن من اللستة بالترتيب — أول
حاوية أول ٢٠ طن، والتانية الـ٢٠ اللي بعدهم، وهكذا لحد ما الطلبية تخلص.
البجزة الواحدة بتدخل حاوية واحدة، ومابتتحمّلش مرتين، واللستة لما تخلص بنقف.

الحساب بيشتغل مرة واحدة على الحفظ:
- البجزات اللي اتحمّلت على حاوية قبل كده بتفضل مكانها — مفيش نقل صامت.
- التوزيع بيكمّل بس البجزات اللي لسه من غير حاوية، على الحاويات اللي لسه
  فيها سعة من وزنها الصافي.
- إعادة الحفظ مش بتزوّد ولا بتكرّر: نفس المدخلات بتطلّع نفس النتيجة.
"""

from decimal import Decimal

from dcp.models import ExportBagsContainer, Preparation

THOUSAND = Decimal("1000")


def bag_tons(preparation):
    return Decimal(preparation.bag.weight_kg or 0) / THOUSAND


def container_tons(container):
    """سعة الحاوية: الوزن الصافي اللي اتكتب على شاشة التحميل (طن)."""
    return Decimal(container.net_wt or 0)


def allocate(loading):
    """يوزّع المتجهّز على حاويات التحميل بالوزن وبالترتيب. بيرجّع ملخّص."""
    containers = list(
        ExportBagsContainer.objects.filter(loading=loading).order_by("position", "pk")
    )
    if not containers or loading.instalment_id is None:
        return {"assigned": 0, "containers": len(containers), "left": 0}
    # التوزيع للبجزات بس: الشكاير مش مرقّمة، فما ينفعش تاخد أرقام بجزات
    # ولا تلمس تجهيز قسم تاني
    if loading.section != "bags_export":
        return {"assigned": 0, "containers": len(containers), "left": 0}

    # اللي اتحمّل قبل كده بيفضل زي ما هو
    taken = {prep.bag_id for prep in Preparation.objects.filter(container__in=containers)}
    used_tons = {}
    for prep in Preparation.objects.filter(container__in=containers).select_related("bag"):
        used_tons[prep.container_id] = used_tons.get(prep.container_id, Decimal("0")) + bag_tons(prep)

    free = list(
        Preparation.objects.filter(
            section=loading.section, instalment_id=loading.instalment_id, container__isnull=True
        )
        .select_related("bag")
        .order_by("prepared_at", "pk")
    )

    assigned = 0
    for container in containers:
        capacity = container_tons(container) - used_tons.get(container.pk, Decimal("0"))
        if capacity <= 0:
            continue
        running = Decimal("0")
        while free and running < capacity:
            prep = free[0]
            tons = bag_tons(prep)
            if running > 0 and running + tons > capacity:
                break
            free.pop(0)
            if prep.bag_id in taken:
                continue
            prep.container = container
            prep.save(update_fields=["container"])
            taken.add(prep.bag_id)
            running += tons
            assigned += 1

    return {"assigned": assigned, "containers": len(containers), "left": len(free)}


def container_numbers(container):
    """أرقام البجزات اللي على الحاوية، بترتيب التجهيز."""
    return [
        prep.bag.number
        for prep in Preparation.objects.filter(container=container)
        .select_related("bag")
        .order_by("prepared_at", "pk")
    ]
