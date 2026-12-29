from django.apps import AppConfig


class PaConfig(AppConfig):
    """مصنع حمض الفسفوريك (PA): شل فاضي، وأقسامه بتتضاف واحدة واحدة."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "pa"
    verbose_name = "حمض الفسفوريك"
