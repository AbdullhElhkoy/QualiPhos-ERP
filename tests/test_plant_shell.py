"""شل واحد للمصانع: GCC على شل التطبيق، واسم المصنع في المسار بعد الرئيسية."""

import re

from django.test import TestCase

from gcc.models import Plant
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class PlantShellTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()
            plant, _created = Plant.objects.get_or_create(
                code="GCC1",
                defaults={"name_ar": "مصنع GCC1", "name_en": "GCC1 plant"},
            )
            if not plant.is_active:
                plant.is_active = True
                plant.save(update_fields=["is_active"])

    def _get(self, path, user="admin", language="ar"):
        client = client_for(self.fx["users"][user], language=language)
        with frozen_time():
            return client.get(path).content.decode("utf-8")

    @staticmethod
    def _crumbs(html):
        """نصوص المسار بالترتيب، من غير الفواصل."""
        start = html.find('class="dcp-crumbs"')
        if start < 0:
            return []
        block = html[start:html.find("</div>", start)]
        parts = [t.strip() for t in re.findall(r">([^<>]+)<", block) if t.strip()]
        return [p for p in parts if p != "›"]

    def test_a_dcp_screen_puts_the_plant_after_home(self):
        self.assertEqual(self._crumbs(self._get("/entry/church-production/acid/"))[:2], ["الرئيسية", "DCP"])

    def test_the_dcp_home_does_not_repeat_the_plant(self):
        self.assertEqual(self._crumbs(self._get("/dcp/")), ["الرئيسية", "DCP"])

    def test_a_gcc_plant_home_is_home_then_the_plant(self):
        self.assertEqual(self._crumbs(self._get("/gcc/GCC1/")), ["الرئيسية", "GCC1"])

    def test_a_gcc_screen_is_home_plant_page(self):
        crumbs = self._crumbs(self._get("/gcc/GCC1/production/"))
        self.assertEqual(crumbs[:2], ["الرئيسية", "GCC1"])
        self.assertGreaterEqual(len(crumbs), 3)

    def test_gcc_uses_the_app_shell(self):
        html = self._get("/gcc/GCC1/")
        for marker in ('class="dcp-search"', 'class="dcp-theme"', 'class="dcp-nav"', 'value="en"'):
            self.assertIn(marker, html)

    def test_no_plant_switcher_anywhere(self):
        for path in ("/dcp/", "/gcc/GCC1/", "/entry/church-production/acid/"):
            self.assertNotIn("تغيير المصنع", self._get(path))

    def test_english_crumb_uses_the_same_plant_code(self):
        crumbs = self._crumbs(self._get("/gcc/GCC1/production/", language="en"))
        self.assertEqual(crumbs[:2], ["Home", "GCC1"])


class CrossPlantSearchTests(TestCase):
    """«البيانات المسجلة» لكل مصنع لوحده، و«البحث» هو اللي بيجمع المصانع."""

    @classmethod
    def setUpTestData(cls):
        from datetime import date

        from gcc import models as gcc_models

        with frozen_time():
            cls.fx = build_fixtures()
            cls.plant, _ = gcc_models.Plant.objects.get_or_create(
                code="GCC1", defaults={"name_ar": "مصنع GCC1", "name_en": "GCC1 plant"},
            )
            cls.plant.is_active = True
            cls.plant.save(update_fields=["is_active"])
            token = gcc_models.set_current_plant(cls.plant)
            try:
                report = gcc_models.ShiftReport.objects.create(
                    date=date(2026, 12, 25), shift_no=1, shift_group="A",
                )
                gcc_models.Bag.objects.create(report=report, number=777, c_number=12)
            finally:
                gcc_models.reset_current_plant(token)

    def _get(self, path, user="admin"):
        client = client_for(self.fx["users"][user], language="ar")
        with frozen_time():
            return client.get(path).content.decode("utf-8")

    def test_the_plant_listing_has_only_its_own_rows(self):
        html = self._get("/listing/")
        self.assertIn("البيانات المسجلة", html)
        self.assertNotIn("GCC1", html)
        self.assertNotIn("777", html)

    def test_the_plant_listing_has_no_plant_column(self):
        self.assertNotIn("<th>المصنع</th>", self._get("/listing/"))

    def test_the_search_shows_every_plant_with_its_name(self):
        html = self._get("/search/")
        self.assertIn("<th>المصنع</th>", html)
        self.assertIn("GCC1", html)
        self.assertIn("777", html)

    def test_a_plant_the_user_cannot_open_is_not_in_the_search(self):
        self.plant.allowed_roles = "admin"
        self.plant.save(update_fields=["allowed_roles"])
        html = self._get("/search/", user="specialist")
        self.assertNotIn("GCC1", html)
        self.assertNotIn("777", html)
