"""الحفظ المرفوض ما يضيّعش اللي اتكتب: القيم ترجع، والخطأ على صفه بس."""

from decimal import Decimal

import re

from django.test import TestCase

from dcp.models import Bag, DeliveryLine, SackGroup
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class PackingKeepsInputTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _free_bag(self):
        """بجزة لسه ما اتعبتّتش وما اتسلّمتش."""
        used = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        used |= set(DeliveryLine.objects.values_list("bag_id", flat=True))
        return Bag.objects.exclude(pk__in=used).order_by("number").first()

    def test_a_rejected_row_keeps_every_row_he_typed(self):
        from dcp.views.packing_views import _batch_codes

        bag = self._free_bag()
        self.assertIsNotNone(bag)
        batch = _batch_codes()[0]
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            response = client.post("/entry/sacks/", {
                "row0_bag": str(bag.number),
                "row0_code": "",
                "row0_batch": batch,
                "row1_bag": "12x",
                "row1_code": "",
                "row1_batch": batch,
            }, follow=True)
        html = response.content.decode("utf-8")

        # مفيش حاجة اتحفظت
        self.assertFalse(SackGroup.objects.filter(source_bag=bag).exists())
        # والصفوف اللي كتبها رجعت بقيمها
        self.assertIn(f'name="row0_bag"', html)
        self.assertIn(f'value="{bag.number}"', html)
        self.assertIn('value="12x"', html)
        self.assertIn(f'value="{batch}"', html)
        # والخطأ على صف واحد بس
        self.assertIn("رقم البجزة أرقام بس", html)
        self.assertEqual(html.count('class="pk-new is-bad"'), 1)


class PreparationKeepsSheetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_rejected_sheet_comes_back_with_every_row_and_marks_the_bad_ones(self):
        from dcp.models import Preparation

        before = Preparation.objects.count()
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            response = client.post("/entry/preparation/sacks_local/", {
                "row_ton": ["999999", "888888"],
                "row_code": ["", ""],
                "row_sacks": ["10", "12"],
            }, follow=True)
        html = response.content.decode("utf-8")

        self.assertEqual(Preparation.objects.count(), before)
        self.assertIn('value="999999"', html)
        self.assertIn('value="888888"', html)
        self.assertIn('value="10"', html)
        self.assertIn('value="12"', html)
        self.assertEqual(html.count('class="pk-new is-bad"'), 2)


class LoadingKeepsInputTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _make_floor_sack(self):
        """بالة شكاير على الأرضية: متعبّية، مش متجهّزة، ومش متحمّلة."""
        from dcp.models import PackingBatch, SackGroup

        from dcp.models import Preparation

        used = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        used |= set(Preparation.objects.values_list("bag_id", flat=True))
        bag = Bag.objects.exclude(pk__in=used).order_by("number").first()
        batch = PackingBatch.objects.first()
        group = SackGroup.objects.create(
            source_bag=bag,
            sacks_count=40,
            packing_batch=batch.code,
            pallet_no=9001,
            classification="G",
            report=self.fx["reports"]["now"],
        )
        # البالة لازم تكون دخلت المخزن بالتسليمات عشان تظهر في الفرش
        DeliveryLine.objects.create(delivery=self.fx["delivery"], sack_group=group)
        return group

    def test_a_rejected_local_loading_keeps_the_truck_and_the_picked_pallets(self):
        from dcp.views.loading_views import _floor_sacks

        group = self._make_floor_sack()
        floor = _floor_sacks()
        self.assertTrue(floor, "مفيش شكاير فرش بعد الإنشاء")
        pallet_no = group.pallet_no
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        with frozen_time():
            response = client.post("/entry/loading/sacks-local/", {
                "customer": "",
                "car_number": "ط ط ب 4321",
                "note": "ملاحظة",
                "floor_pick": [str(pallet_no)],
            }, follow=True)
        html = response.content.decode("utf-8")
        self.assertIn("اسم العميل مطلوب", html)
        self.assertIn('value="ط ط ب 4321"', html)
        self.assertIn('value="ملاحظة"', html)
        self.assertIn(f'value="{pallet_no}" checked', html)


class ClassifyKeepsInputTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_rejected_classification_keeps_the_chemistry_he_typed(self):
        group = self.fx["groups"]["g1"]
        bag = group.bags.first()
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        with frozen_time():
            response = client.post("/entry/production/classify/", {
                f"group{group.pk}_note": "ملاحظة تجربة",
                f"bag{bag.pk}_im": "X",
            }, follow=True)
        html = response.content.decode("utf-8")
        # الحفظ اترفض بسبب العلامة الغلط، والملاحظة اللي كتبها رجعت زي ما هي
        self.assertIn("لازم W أو R", html)
        self.assertIn("ملاحظة تجربة", html)


class ListsKeepInputTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_rejected_customer_keeps_the_code_he_typed(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        with frozen_time():
            response = client.post("/lists/", {
                "action": "customer",
                "customer_name": "",
                "customer_code": "C-991",
            }, follow=True)
        html = response.content.decode("utf-8")
        self.assertIn("ناقص: اسم العميل", html)
        self.assertIn('value="C-991"', html)


class WarehouseWasteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        return client

    def test_the_page_lists_the_six_tiles(self):
        html = self._client().get("/entry/preparation/waste/").content.decode("utf-8")
        for label in (
            "هادر شكاير محلي (غير مجهزة)",
            "هادر شكاير تصدير (غير مجهزة)",
            "هادر شكاير تصدير (تم تجهيزها)",
            "هادر شكاير محلي (تم تجهيزها)",
            "هادر بجزات تصدير (تم تجهيزها)",
            "هادر بجزات (لم يتم تجهيزها)",
        ):
            self.assertIn(label, html)

    def test_a_waste_entry_and_its_return_are_recorded(self):
        from dcp.models import WarehouseWaste, WarehouseWasteReturn

        client = self._client()
        with frozen_time():
            client.post("/entry/preparation/waste/", {
                "action": "waste", "category": "sacks_local_raw", "quantity": "2.5", "note": "تجربة",
                "numbers": "9851",
            }, follow=True)
        waste = WarehouseWaste.objects.order_by("-pk").first()
        self.assertIsNotNone(waste)
        self.assertEqual(waste.kind, "sacks")
        self.assertEqual(str(waste.quantity), "2.500")

        with frozen_time():
            client.post("/entry/preparation/waste/", {
                "action": "return", "waste": waste.pk, "destination": "kansa",
                "quantity": "1", "category": "sacks_local_raw",
            }, follow=True)
        self.assertEqual(WarehouseWasteReturn.objects.filter(waste=waste).count(), 1)
        waste.refresh_from_db()
        self.assertEqual(str(waste.remaining), "1.500")

    def test_a_return_bigger_than_what_is_left_is_refused_and_keeps_the_input(self):
        from dcp.models import WarehouseWaste

        client = self._client()
        with frozen_time():
            client.post("/entry/preparation/waste/", {
                "action": "waste", "category": "bags_raw", "quantity": "3", "numbers": "777",
            }, follow=True)
        waste = WarehouseWaste.objects.order_by("-pk").first()
        with frozen_time():
            response = client.post("/entry/preparation/waste/", {
                "action": "return", "waste": waste.pk, "destination": "production",
                "quantity": "9", "category": "bags_raw",
            }, follow=True)
        html = response.content.decode("utf-8")
        self.assertIn("المتبقي من الهادر", html)
        self.assertIn('value="9"', html)
        self.assertEqual(waste.returns.count(), 0)


class ExportLoadingKeepsRowsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_rejected_export_loading_keeps_the_container_rows(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        with frozen_time():
            response = client.post("/entry/loading/bags-export/", {
                "row_container": ["CONT-1", ""],
                "row_container2": ["", ""],
                "row_gross_0": "25",
                "row_net_0": "24.5",
                "row_gross_1": "",
                "row_net_1": "",
            }, follow=True)
        html = response.content.decode("utf-8")
        self.assertIn('value="CONT-1"', html)
        self.assertIn('value="25"', html)
        self.assertIn('value="24.5"', html)


class WasteDeductionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _floor_group(self):
        """بالة شكاير في المخزن، بجزتها مش متجهزة."""
        from dcp.models import PackingBatch, Preparation

        used = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        used |= set(Preparation.objects.values_list("bag_id", flat=True))
        bag = Bag.objects.exclude(pk__in=used).order_by("number").first()
        batch = PackingBatch.objects.first()
        group = SackGroup.objects.create(
            source_bag=bag, sacks_count=40, packing_batch=batch.code,
            pallet_no=9101, classification="G", report=self.fx["reports"]["now"],
        )
        DeliveryLine.objects.create(delivery=self.fx["delivery"], sack_group=group)
        return group

    def test_a_ton_turned_into_waste_leaves_the_floor_list(self):
        from dcp.views.loading_views import _floor_sacks

        group = self._floor_group()
        before = {row["pallet_no"] for row in _floor_sacks()}
        self.assertIn(group.pallet_no, before)

        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            client.post("/entry/preparation/waste/", {
                "action": "waste", "category": "sacks_local_raw", "quantity": "1",
                "numbers": str(group.pallet_no),
            }, follow=True)
        after = {row["pallet_no"] for row in _floor_sacks()}
        self.assertNotIn(group.pallet_no, after)

    def test_a_waste_return_to_kansa_adds_its_own_line_to_the_balance(self):
        from dcp.models import WarehouseWaste, WarehouseWasteReturn
        from dcp.views.church_views import _church_totals

        waste = WarehouseWaste.objects.create(
            category="sacks_local_raw", kind="sacks", quantity="4", numbers="9101",
        )
        WarehouseWasteReturn.objects.create(waste=waste, destination="kansa", quantity="3")
        with frozen_time():
            totals = _church_totals()
        self.assertEqual(totals["store_waste_available"], Decimal("3"))


class ClearedFieldStaysClearedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_field_he_cleared_comes_back_empty_not_with_the_old_value(self):
        group = self.fx["groups"]["g1"]
        group.note = "ملاحظة قديمة"
        group.save(update_fields=["note"])
        bag = group.bags.first()
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        with frozen_time():
            response = client.post("/entry/production/classify/", {
                f"group{group.pk}_note": "",
                f"bag{bag.pk}_im": "X",
            }, follow=True)
        html = response.content.decode("utf-8")
        self.assertIn("لازم W أو R", html)          # الحفظ اترفض فعلاً
        box = re.search(
            r'name="group%d_note"[^>]*>(.*?)</textarea>' % group.pk, html, re.S)
        self.assertIsNotNone(box)
        self.assertEqual(box.group(1).strip(), "")  # والممسوح فضل ممسوح
