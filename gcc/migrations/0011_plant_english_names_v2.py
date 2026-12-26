"""الأسماء الإنجليزية زي ما صاحب العمل كتبها: الكود عنوان، والاسم سطر تحته."""

from django.db import migrations

NAMES = {
    "DCP": "Di-calcium phosphate",
    "GCC1": "Granular Calcium Chloride 1",
    "GCC2": "Granular Calcium Chloride 2",
}
OLD = {
    "DCP": "Dicalcium Phosphate",
    "GCC1": "Calcium Chloride Granular 1",
    "GCC2": "Calcium Chloride Granular 2",
}


def forwards(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    for code, name in NAMES.items():
        Plant.objects.filter(code__iexact=code).update(name_en=name)


def backwards(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    for code, name in OLD.items():
        Plant.objects.filter(code__iexact=code).update(name_en=name)


class Migration(migrations.Migration):
    dependencies = [("gcc", "0010_plant_english_names")]
    operations = [migrations.RunPython(forwards, backwards)]
