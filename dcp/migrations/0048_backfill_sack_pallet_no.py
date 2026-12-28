"""رقم البالته لكل مجموعة شكاير قديمة: متسلسل جوه باتش التعبئة."""

from django.db import migrations


def fill(apps, schema_editor):
    SackGroup = apps.get_model("dcp", "SackGroup")
    seen = {}
    for group in SackGroup.objects.order_by("packing_batch", "opened_at", "pk"):
        if group.pallet_no:
            seen[group.packing_batch] = max(seen.get(group.packing_batch, 0), group.pallet_no)
            continue
        nxt = seen.get(group.packing_batch, 0) + 1
        seen[group.packing_batch] = nxt
        SackGroup.objects.filter(pk=group.pk).update(pallet_no=nxt)


class Migration(migrations.Migration):
    dependencies = [("dcp", "0047_sack_pallet_no")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
