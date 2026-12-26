"""GCC1 and GCC2 exist from day one, but stay inactive until the isolation
tests for every screen pass — an inactive plant is a 404, not a hidden tab."""

from django.db import migrations


def seed(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    for code, name in (("gcc1", "GCC 1"), ("gcc2", "GCC 2")):
        Plant.objects.get_or_create(code=code, defaults={"name": name, "is_active": False})


def unseed(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    Plant.objects.filter(code__in=["gcc1", "gcc2"]).delete()


class Migration(migrations.Migration):
    dependencies = [("gcc", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
