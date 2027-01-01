"""يكمّل أي مفتاح صلاحية جديد (زي prep.delete) للحسابات الموجودة.

الصفوف الموجودة مابتتلمسش: أي حد ظبط صلاحياته من الفورم يفضل زي ما هو.
المفاتيح اللي بتتضاف هنا هي اللي ناقصة بس، والقيم بتيجي من default_grants،
فمفتاح زي prep.delete بيوصل لرؤساء الأقسام بس.
"""

from django.db import migrations


def _allows(plant, user):
    roles = [part.strip() for part in (plant.allowed_roles or "").split(",") if part.strip()]
    if not roles or getattr(user, "is_superuser", False):
        return True
    return getattr(user, "role", "") in roles


def backfill(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Permission = apps.get_model("accounts", "Permission")
    Plant = apps.get_model("gcc", "Plant")
    from accounts.permissions import default_grants

    plants = list(Plant.objects.filter(is_dcp=False, is_active=True))
    for user in User.objects.filter(is_active=True):
        codes = [plant.code for plant in plants if _allows(plant, user)]
        existing = set(
            Permission.objects.filter(user=user).values_list("section", flat=True)
        )
        rows = [
            Permission(user=user, section=key, can_view=view, can_add=add, can_edit=edit)
            for key, view, add, edit in default_grants(user, codes)
            if key not in existing
        ]
        if rows:
            Permission.objects.bulk_create(rows, ignore_conflicts=True)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_backfill_permissions"),
        ("gcc", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
