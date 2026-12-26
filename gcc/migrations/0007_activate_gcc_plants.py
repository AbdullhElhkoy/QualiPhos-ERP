"""GCC1 and GCC2 go live.

The user's word: "فعّل كله". Both plants were seeded inactive so an unfinished
screen could not be reached; the screens are in place now, so the data flip
lives in a migration and survives any deploy.
"""

from django.db import migrations


def activate(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    Plant.objects.filter(is_dcp=False).update(is_active=True)


def deactivate(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    Plant.objects.filter(is_dcp=False).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [("gcc", "0006_customerreturn_warehousereturn")]
    operations = [migrations.RunPython(activate, deactivate)]
