from django.test import TestCase
from django.urls import reverse

from dcp.models import AnalysisItem
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class AnalysisItemsPage(TestCase):
    """صفحة عناصر التحليل: إضافة عنصر، ومنع الأكواد الغلط، وإيقاف بدل المسح."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["manager"], language="ar")

    def _add(self, client, **fields):
        data = {"kind": "CHEM", "code": "MG", "label": "ماغنسيوم", "unit": "%", "position": "1"}
        data.update(fields)
        return client.post(reverse("dcp:analysis_items"), data, follow=True)

    def test_the_page_opens(self):
        r = self._client().get(reverse("dcp:analysis_items"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "عناصر التحليل")

    def test_a_new_item_is_added(self):
        client = self._client()
        self._add(client, code="mg")
        item = AnalysisItem.objects.get(code="MG")
        self.assertEqual(item.kind, AnalysisItem.CHEM)
        self.assertEqual(item.label, "ماغنسيوم")
        self.assertTrue(item.is_active)

    def test_a_reserved_code_is_refused(self):
        client = self._client()
        r = self._add(client, code="MC")
        self.assertFalse(AnalysisItem.objects.filter(code="MC").exists())
        self.assertContains(r, "ما اتضافش")

    def test_a_duplicate_code_is_refused(self):
        client = self._client()
        self._add(client, code="MG")
        r = self._add(client, code="MG", label="تاني")
        self.assertEqual(AnalysisItem.objects.filter(code="MG").count(), 1)
        self.assertContains(r, "مستخدم")

    def test_a_code_with_arabic_or_symbols_is_refused(self):
        client = self._client()
        r = self._add(client, code="مغ")
        self.assertFalse(AnalysisItem.objects.filter(label="ماغنسيوم").exists())
        self.assertContains(r, "حروف إنجليزي")

    def test_a_missing_label_is_refused(self):
        client = self._client()
        r = self._add(client, code="MG", label="  ")
        self.assertFalse(AnalysisItem.objects.filter(code="MG").exists())
        self.assertContains(r, "ما اتضافش")

    def test_stopping_an_item_keeps_it(self):
        client = self._client()
        self._add(client, code="MG")
        item = AnalysisItem.objects.get(code="MG")
        client.post(reverse("dcp:analysis_items"),
                    {"action": "toggle", "item": item.pk}, follow=True)
        item.refresh_from_db()
        self.assertFalse(item.is_active)
        self.assertTrue(AnalysisItem.objects.filter(pk=item.pk).exists())
        client.post(reverse("dcp:analysis_items"),
                    {"action": "toggle", "item": item.pk}, follow=True)
        item.refresh_from_db()
        self.assertTrue(item.is_active)

    def test_a_reader_cannot_add(self):
        reader = client_for(self.fx["users"]["specialist"], language="ar")
        reader.post(reverse("dcp:analysis_items"),
                    {"kind": "CHEM", "code": "MG", "label": "ماغنسيوم"}, follow=True)
        self.assertFalse(AnalysisItem.objects.filter(code="MG").exists())


class AnalysisItemEntry(TestCase):
    """عنصر كيميائي جديد بقاعدة أحمر: البجزة تطلع R والسبب اسم العنصر."""

    def test_a_new_chemical_item_with_an_r_rule_makes_the_bag_red(self):
        from datetime import timedelta
        from decimal import Decimal

        from django.http import QueryDict

        from dcp import production
        from dcp.class_rules import DEFAULT_ROWS
        from dcp.models import ClassRules, DcpReport

        with frozen_time():
            fx = build_fixtures()
        item = AnalysisItem.objects.create(
            kind=AnalysisItem.CHEM, code="MG", label="ماغنسيوم", unit="%")
        report = DcpReport.objects.order_by("pk").first()
        ClassRules.objects.create(
            effective_from=report.date - timedelta(days=1),
            rows=DEFAULT_ROWS + [["MG", ">", "1", "R"]],
            height_limit=Decimal("105"), ca_f_is_red=True,
        )

        post = QueryDict(mutable=True)
        for group in report.groups.all():
            for field, code, _label, _trail in production.CHEM_FIELDS:
                value = group.values.get(code)
                if value is not None:
                    post[f"group{group.pk}_{field}"] = str(value)
        group = report.groups.order_by("pk").first()
        post[f"x_{group.pk}_{item.pk}"] = "2"

        count, problems = production.save_classification(report, post)
        self.assertEqual(problems, [])
        self.assertGreater(count, 0)
        bag = report.bags.filter(group=group).order_by("number").first()
        bag.refresh_from_db()
        self.assertEqual(bag.classification, "R")
        self.assertIn("ماغنسيوم", bag.rc_codes)
        # والقيمة اتحفظت على العينة
        from dcp.models import SampleResult

        saved = SampleResult.objects.get(sample=group, item=item)
        self.assertEqual(saved.value, Decimal("2"))


class TonStory(TestCase):
    """قصة الطن: صفحة /ton/?ton=<رقم> بتعرض الإنتاج والتحليل والتعبئة والتسليم."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_the_page_opens_with_a_bag_story(self):
        from dcp.models import Bag

        bag = Bag.objects.select_related("cycle").order_by("pk").first()
        admin = client_for(self.fx["users"]["manager"], language="ar")
        r = admin.get(reverse("portal:ton_story"), {"ton": bag.number})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "قصة الطن")
        self.assertContains(r, f"طن {bag.number}")

    def test_an_unknown_number_says_so(self):
        client = client_for(self.fx["users"]["manager"], language="ar")
        r = client.get(reverse("portal:ton_story"), {"ton": "999999"})
        self.assertContains(r, "مفيش طن بالرقم ده")


class PhysicalItemMark(TestCase):
    """علامة R على عنصر فيزيائي: البجزة تبقى R في العرض وفي إعادة التصنيف."""

    def _phys_item(self):
        """العنصر الفيزيائي COLOR: الـmigration بتعمله من الأسباب، ولو مش موجود بنعمله."""
        item = AnalysisItem.objects.filter(kind=AnalysisItem.PHYS).order_by("position", "pk").first()
        if item is None:
            item = AnalysisItem.objects.create(
                kind=AnalysisItem.PHYS, code="COLOR", label="اللون", position=1)
        return item

    def _label(self, item):
        return item.label or item.code

    def _bag(self):
        from dcp.models import Bag

        return (
            Bag.objects.select_related("group", "report")
            .exclude(classification="R")
            .order_by("pk")
            .first()
        )

    def test_classify_bag_sees_a_physical_mark(self):
        from dcp.classification import classify_bag
        from dcp.models import BagResult

        with frozen_time():
            build_fixtures()
        item = self._phys_item()
        bag = self._bag()
        BagResult.objects.create(bag=bag, item=item, level="R")
        self.assertEqual(classify_bag(bag), "R")

    def test_reclassify_keeps_the_red_from_a_physical_mark(self):
        from dcp.models import BagResult
        from dcp.production import reclassify_bag

        with frozen_time():
            build_fixtures()
        item = self._phys_item()
        bag = self._bag()
        BagResult.objects.create(bag=bag, item=item, level="R")
        reclassify_bag(bag)
        bag.refresh_from_db()
        self.assertEqual(bag.classification, "R")
        self.assertIn(self._label(item), bag.rc_codes)

    def test_r_posted_from_the_screen_makes_the_bag_red(self):
        from django.http import QueryDict

        from dcp import production
        from dcp.models import Bag, DcpReport

        with frozen_time():
            build_fixtures()
        item = self._phys_item()
        report = DcpReport.objects.order_by("pk").first()
        post = QueryDict(mutable=True)
        for group in report.groups.all():
            for field, code, _label, _trail in production.CHEM_FIELDS:
                value = group.values.get(code)
                if value is not None:
                    post[f"group{group.pk}_{field}"] = str(value)
        bag = Bag.objects.filter(report=report).order_by("number").first()
        post[f"x_{bag.pk}_{item.pk}"] = "R"

        count, problems = production.save_classification(report, post)
        self.assertEqual(problems, [])
        self.assertGreater(count, 0)
        bag.refresh_from_db()
        self.assertEqual(bag.classification, "R")
        self.assertIn(self._label(item), bag.rc_codes)
