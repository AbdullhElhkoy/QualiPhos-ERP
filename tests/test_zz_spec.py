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

from dcp.class_rules import capability_limits, DEFAULT_ROWS

TODAY = _tz.localdate()


class CapabilityLimits(TestCase):
    """حدود Cp/Cpk من قواعد التصنيف: الأحمر والأبيض بس، مش من حدود الشاشة."""

    def test_mc_upper_limit_is_the_smallest_greater_rule(self):
        # القيم الأصلية: MC > 4 → R و MC > 3 → W، فالحد الأعلى 3.
        _lsl, usl = capability_limits(DEFAULT_ROWS, "MC")
        self.assertEqual(usl, Decimal("3"))

    def test_p2o5_lower_limit_is_the_largest_less_rule(self):
        # P2O5 < 39 → R و P2O5 <= 40.5 → W، فالحد الأدنى 40.5، ومفيش حد أعلى
        # لأن P2O5 > 40.5 نتيجتها G+Y مش أحمر ولا أبيض.
        lsl, usl = capability_limits(DEFAULT_ROWS, "P2O5")
        self.assertEqual(lsl, Decimal("40.5"))
        self.assertIsNone(usl)

    def test_a_property_without_red_or_white_rules_has_no_limits(self):
        rows = [["CL", ">", "1", "B"], ["CL", "<", "0.5", "G"]]
        self.assertEqual(capability_limits(rows, "CL"), (None, None))

    def test_the_analysis_data_carries_the_rule_limits(self):
        # شاشة التحليل مالهاش مسار في dcp/urls.py (مش مربوطة)، فبنتأكد من
        # الداتا اللي بتتبني بدل ما نفتح صفحة مش موجودة.
        from dcp.views.analysis_views import _demo_rows, build_analysis

        data = build_analysis(_demo_rows(), {"date_from": "2026-12-01", "date_to": "2026-12-25"})
        limits = {code: (lsl, usl) for code, _label, _unit, lsl, usl in data["rule_limits"]}
        self.assertEqual(limits["MC"][1], Decimal("3"))
        self.assertEqual(limits["P2O5"][0], Decimal("40.5"))
        mc = [p for p in data["properties"] if p["code"] == "MC"][0]
        self.assertEqual(mc["usl"], Decimal("3"))
