"""البيانات المسجلة: الافتراضي كل البيانات، والفلتر تضييق اختياري."""

import re

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random


class RecordsDefaultAllTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_default_view_is_all(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            response = client.get("/records/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "كل البيانات المسجلة")
        self.assertNotContains(response, "الشيفت الحالي")

    def test_default_matches_explicit_all(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            default = client.get("/records/production/")
            explicit = client.get("/records/production/?view=all")
        self.assertEqual(default.status_code, 200)
        self.assertContains(default, "كل البيانات المسجلة")
        # نفس عدد صفوف البيانات في الحالتين (الاستعلام الصريح بيزوّد ?view=all في اللينكات بس)
        self.assertEqual(default.content.count(b"<tr"), explicit.content.count(b"<tr"))

    def test_narrowing_still_works(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            narrowed = client.get("/records/?view=current")
        self.assertEqual(narrowed.status_code, 200)
        self.assertContains(narrowed, "الشيفت الحالي")
