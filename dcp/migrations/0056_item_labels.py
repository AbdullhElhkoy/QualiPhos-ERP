"""الاسم الفاضي لعنصر تحليل بياخد الكود بتاعه.

الترحيل 0053 عمل العناصر الفيزيائية باسم السبب، وأسباب الطبيعة في الإنتاج
أسماؤها فاضية، فالعناصر طلعت بأعمدة من غير عنوان. الكود هو الاسم الافتراضي.
"""

from django.db import migrations


def fill_labels(apps, schema_editor):
    AnalysisItem = apps.get_model("dcp", "AnalysisItem")
    for item in AnalysisItem.objects.filter(label=""):
        item.label = item.code
        item.save(update_fields=["label"])


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0055_clear_physical_marks"),
    ]

    operations = [
        migrations.RunPython(fill_labels, migrations.RunPython.noop),
    ]
