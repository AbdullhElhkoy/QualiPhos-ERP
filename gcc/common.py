"""Shared helpers for GCC views: the plant from the URL, the base context, numbers."""

from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _t

from gcc import models, shifts


def plant_or_404(request):
    plant = getattr(request, "gcc_plant", None)
    if plant is None:
        raise models.PlantNotSet("مفيش مصنع في الرابط.")
    return plant


def base_context(request, plant):
    return {
        "plant": plant,
        "plants": models.Plant.objects.filter(is_active=True),
        "shift": shifts.current_shift(),
    }


def decimal_or_none(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None
