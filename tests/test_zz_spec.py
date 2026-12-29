from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from dcp.classification import evaluate
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class SpecTable(TestCase):
    def test_saved_table_drives_classification(self):
        with frozen_time():
            fx = build_fixtures()
        manager = client_for(fx["users"]["manager"], language="ar")
        self.assertEqual(evaluate({"MC": "3.5"})[0], "W")
        r = manager.post(reverse("dcp:spec_bags"), {"prop": ["MC"], "op": [">"], "number": ["5"],
                                              "result": ["R"], "height_limit": "105"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(evaluate({"MC": "3.5"})[0], "")
        self.assertContains(manager.get(reverse("dcp:spec_bags")), 'value="5"')


class SpecVersioning(TestCase):
    """كل بجزة بتتحاكم على نسخة القواعد السارية في تاريخ إنتاجها."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _version(self, day, number="5", result="R"):
        from datetime import date
        from dcp.models import ClassRules

        return ClassRules.objects.create(
            effective_from=date.fromisoformat(day),
            rows=[["MC", ">", number, result]],
            height_limit=Decimal("105"),
            ca_f_is_red=True,
        )

    def test_a_new_version_does_not_change_an_older_bag(self):
        from datetime import date
        from dcp.classification import classify_bag
        from dcp.models import Bag

        bag = Bag.objects.select_related("report").first()
        produced = bag.report.date
        # نسخة سارية قبل الإنتاج: MC أكبر من 5 تبقى R
        self._version((produced - timedelta(days=3)).isoformat(), "5", "R")
        old_result = classify_bag(bag)
        # نسخة جديدة بعد الإنتاج بتغيّر الحد — البجزة القديمة ما تتأثرش
        self._version((produced + timedelta(days=1)).isoformat(), "0.5", "R")
        self.assertEqual(classify_bag(bag), old_result)

    def test_the_same_bag_uses_the_rules_of_its_own_date(self):
        from dcp.classification import evaluate

        self._version("2026-12-01", "5", "R")
        self._version("2026-12-20", "2", "R")
        # 2026-12-05: النسخة الأولى (MC أكبر من 5)
        self.assertEqual(evaluate({"MC": "3"}, None, on_date=date(2026, 12, 5))[0], "")
        # 2026-12-25: النسخة التانية (MC أكبر من 2) → R
        self.assertEqual(evaluate({"MC": "3"}, None, on_date=TODAY)[0], "R")

    def test_saving_the_table_with_a_date_creates_a_version(self):
        from dcp.models import ClassRules

        manager = client_for(self.fx["users"]["manager"], language="ar")
        before = ClassRules.objects.count()
        response = manager.post(reverse("dcp:spec_bags"), {
            "prop": ["MC"], "op": [">"], "number": ["4"], "result": ["R"],
            "height_limit": "105", "effective_from": "2026-12-01",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ClassRules.objects.count(), before + 1)
        self.assertEqual(ClassRules.objects.get(effective_from="2026-12-01").rows, [["MC", ">", "4", "R"]])

    def test_saving_the_same_date_updates_that_version(self):
        from dcp.models import ClassRules

        manager = client_for(self.fx["users"]["manager"], language="ar")
        payload = {"prop": ["MC"], "op": [">"], "number": ["4"], "result": ["R"],
                   "height_limit": "105", "effective_from": "2026-12-01"}
        manager.post(reverse("dcp:spec_bags"), payload)
        before = ClassRules.objects.count()
        payload["number"] = ["6"]
        manager.post(reverse("dcp:spec_bags"), payload)
        self.assertEqual(ClassRules.objects.count(), before)
        self.assertEqual(ClassRules.objects.get(effective_from="2026-12-01").rows, [["MC", ">", "6", "R"]])


from django.utils import timezone as _tz

TODAY = _tz.localdate()


class SpecLimits(TestCase):
    """حدود شاشة التحليل: بالنقطة، والحفظ بيرجع القيم زي ما هي من غير مسح."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["manager"], language="ar")

    def _form(self, client):
        """قيم خانات الحدود زي ما الشاشة طلعتها."""
        import re

        html = client.get(reverse("dcp:spec_bags")).content.decode()
        return {
            name: value for name, value in re.findall(
                r'name="((?:min|max)_[A-Z0-9]+)" value="([^"]*)"', html)
        }

    def test_limits_are_shown_with_a_dot(self):
        from dcp.models import SpecLimit

        client = self._client()
        html = client.get(reverse("dcp:spec_bags")).content.decode()
        mc = SpecLimit.for_date("MC", TODAY)
        self.assertIn(f'name="min_MC" value="{mc.min_value.normalize():f}"', html)
        p2o5 = SpecLimit.for_date("P2O5", TODAY)
        self.assertIn('name="max_P2O5" value="41.5"', html)
        self.assertNotIn(",", self._form(client).get("max_P2O5", ""))
        self.assertTrue(p2o5.max_value == Decimal("41.5"))

    def test_saving_the_screen_unchanged_keeps_every_value(self):
        from dcp.models import SpecLimit

        client = self._client()
        before = {
            code: (SpecLimit.for_date(code, TODAY).min_value,
                   SpecLimit.for_date(code, TODAY).max_value)
            for code in ("MC", "P2O5", "F", "CL", "BD", "CA")
        }
        form = self._form(client)
        self.assertTrue(form)
        r = client.post(reverse("dcp:spec_bags"), {**form, "action": "limits"}, follow=True)
        self.assertNotContains(r, "بالنقطة")
        after = {
            code: (SpecLimit.for_date(code, TODAY).min_value,
                   SpecLimit.for_date(code, TODAY).max_value)
            for code in before
        }
        self.assertEqual(before, after)

    def test_a_comma_does_not_wipe_the_limit(self):
        from dcp.models import SpecLimit

        client = self._client()
        form = self._form(client)
        form["min_MC"] = "3,0000"
        r = client.post(reverse("dcp:spec_bags"), {**form, "action": "limits"}, follow=True)
        self.assertContains(r, "بالنقطة")
        limit = SpecLimit.for_date("MC", TODAY)
        self.assertEqual(limit.min_value, Decimal("0"))
        self.assertEqual(limit.max_value, Decimal("3"))

    def test_a_changed_limit_saves_and_shows_back(self):
        from dcp.models import SpecLimit

        client = self._client()
        form = self._form(client)
        form["min_MC"] = "0.5"
        r = client.post(reverse("dcp:spec_bags"), {**form, "action": "limits"}, follow=True)
        self.assertContains(r, "الحدود اتحفظت")
        limit = SpecLimit.for_date("MC", TODAY)
        self.assertEqual(limit.min_value, Decimal("0.5"))
        # والحفظ التاني بنفس الشاشة ما بيرجعش القيمة صفر
        self.assertEqual(self._form(client)["min_MC"], "0.5")

    def test_the_row_order_is_saved_with_the_version(self):
        from dcp.models import ClassRules

        client = self._client()
        client.post(reverse("dcp:spec_bags"), {
            "prop": ["F", "MC", "CL"], "op": [">", ">", ">"],
            "number": ["1800", "4", "1"], "result": ["R", "W", "B"],
            "height_limit": "105", "effective_from": "2026-12-20",
        })
        rules = ClassRules.objects.get(effective_from=date(2026, 12, 20))
        self.assertEqual([row[0] for row in rules.rows], ["F", "MC", "CL"])
        # نفس الصفوف بترتيب تاني = ترتيب تاني محفوظ
        client.post(reverse("dcp:spec_bags"), {
            "prop": ["MC", "F", "CL"], "op": [">", ">", ">"],
            "number": ["4", "1800", "1"], "result": ["W", "R", "B"],
            "height_limit": "105", "effective_from": "2026-12-20",
        })
        rules = ClassRules.objects.get(effective_from=date(2026, 12, 20))
        self.assertEqual([row[0] for row in rules.rows], ["MC", "F", "CL"])
