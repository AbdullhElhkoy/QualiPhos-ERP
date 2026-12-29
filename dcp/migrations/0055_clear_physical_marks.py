"""مسح العلامات الفيزيائية القديمة: IM / OVER / COLOR وسبب الطبيعة.

العلامات دي بقت عناصر تحليل فيزيائية (AnalysisItem + BagResult)، فالقيم القديمة
بتتمسح من السجلات. التصنيف المحفوظ لكل بجزة وأكواد R-C و W-C ما بتتغيرش.
"""

from django.db import migrations


def clear_marks(apps, schema_editor):
    SampleGroup = apps.get_model("dcp", "SampleGroup")
    Bag = apps.get_model("dcp", "Bag")
    SampleGroup.objects.exclude(im_mark="", over_mark="", color_mark="").update(
        im_mark="", over_mark="", color_mark="")
    SampleGroup.objects.exclude(im_mark="").update(im_mark="")
    SampleGroup.objects.exclude(over_mark="").update(over_mark="")
    SampleGroup.objects.exclude(color_mark="").update(color_mark="")
    Bag.objects.exclude(physical_cause__isnull=True).update(physical_cause=None)


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0054_delete_spec_limit"),
    ]

    operations = [
        migrations.RunPython(clear_marks, migrations.RunPython.noop),
    ]
