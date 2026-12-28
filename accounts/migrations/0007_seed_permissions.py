"""صلاحيات كل حساب موجود = اللي كان بيدخله النهاردة بالأدوار والمصانع."""

from django.db import migrations


def _allows(plant, user):
    """زي Plant.allows بالظبط، بس على الموديل التاريخي."""
    roles = [part.strip() for part in (plant.allowed_roles or "").split(",") if part.strip()]
    if not roles or getattr(user, "is_superuser", False):
        return True
    return getattr(user, "role", "") in roles


def seed(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Permission = apps.get_model("accounts", "Permission")
    Plant = apps.get_model("gcc", "Plant")
    from accounts.permissions import default_grants

    plants = list(Plant.objects.filter(is_dcp=False, is_active=True))
    for user in User.objects.all():
        codes = [plant.code for plant in plants if _allows(plant, user)]
        for key, view, add, edit in default_grants(user, codes):
            Permission.objects.update_or_create(
                user=user, section=key,
                defaults={"can_view": view, "can_add": add, "can_edit": edit},
            )


def unseed(apps, schema_editor):
    apps.get_model("accounts", "Permission").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_permission"), ("gcc", "0011_plant_english_names_v2")]
    operations = [migrations.RunPython(seed, unseed)]
