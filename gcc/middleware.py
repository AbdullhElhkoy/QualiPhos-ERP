"""Plant resolution for GCC: the plant comes from the URL, never from the session.

A GCC view that runs without a plant leaves the context empty, so any
plant-scoped query raises instead of returning another plant's rows.
"""

from django.http import Http404
from django.urls import Resolver404, resolve

from gcc import models


class PlantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        plant = None
        code = ""
        try:
            match = resolve(request.path_info)
        except Resolver404:
            match = None
        if match is not None:
            code = (match.kwargs or {}).get("plant_code", "") or ""
        if code:
            plant = models.Plant.objects.filter(code__iexact=code, is_active=True).first()
            if plant is None or not plant.allows(request.user):
                raise Http404("المصنع مش موجود.")
        request.gcc_plant = plant
        request.gcc_plant_code = code
        token = models.set_current_plant(plant)
        try:
            return self.get_response(request)
        finally:
            models.reset_current_plant(token)
