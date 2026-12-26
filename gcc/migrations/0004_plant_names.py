"""Plant naming: Arabic product name plus an English code (owner's spec)."""

from django.db import migrations, models


NAMES = {
    "DCP": "ثنائي فوسفات الكالسيوم",
    "GCC1": "كلوريد الكالسيوم المحبب 1",
    "GCC2": "كلوريد الكالسيوم المحبب 2",
}


def forwards(apps, schema_editor):
    Plant = apps.get_model("gcc", "Plant")
    for code, name in NAMES.items():
        plant = Plant.objects.filter(code__iexact=code).first()
        if plant is None:
            Plant.objects.create(code=code, name_ar=name, is_active=(code == "DCP"),
                                 is_dcp=(code == "DCP"))
        else:
            plant.code = code
            plant.name_ar = name
            plant.is_dcp = code == "DCP"
            plant.is_active = plant.is_active or code == "DCP"
            plant.save()


class Migration(migrations.Migration):
    dependencies = [("gcc", "0003_delivery_loading_loadingline_preparation_sackgroup_and_more")]
    operations = [
        migrations.AddField("plant", "name_ar", models.CharField(default="", max_length=80)),
        migrations.AddField("plant", "is_dcp", models.BooleanField(default=False)),
        migrations.RemoveField("plant", "name"),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
