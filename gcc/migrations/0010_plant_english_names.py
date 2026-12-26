"""الاسم الإنجليزي لكل مصنع — جزء من تسجيل المصنع اللي البوابة بتقرا منه."""

from django.db import migrations

NAMES = {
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
    Plant.objects.all().update(name_en="")


class Migration(migrations.Migration):
    dependencies = [("gcc", "0009_plant_allowed_roles_plant_name_en")]
    operations = [migrations.RunPython(forwards, backwards)]
