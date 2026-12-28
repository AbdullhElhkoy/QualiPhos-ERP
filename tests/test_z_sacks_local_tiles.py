"""شكاير محلي: مربعين — تحميل فرش (أرقام لسه ما اتجهزتش) وتحميل بالتات مجهزة (كمية من المتاح)."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Bag, Customer, Delivery, DeliveryLine, LocalLoading, LocalLoadingRow, Preparation, SackGroup
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random


class SacksLocalTilesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        # تسلسلات PostgreSQL مش بتترجع مع الـrollback، فبنرجّعها زي ما كانت
        # عشان التيستات اللي بعدنا تشوف نفس الأرقام.
        reset_sequences()

    def _client(self):
        return client_for(self.fx["users"]["shift_head"])

    def _floor_group(self):
        """مجموعة شكاير على بالة، وبجزتها مش متجهزة — يعني شكاير فرش."""
        prepared_bags = set(Preparation.objects.values_list("bag_id", flat=True))
        bag = Bag.objects.exclude(pk__in=prepared_bags).first()
        group = SackGroup.objects.create(
            source_bag=bag, sacks_count=20, weight_per_sack_kg=Decimal("25.00"),
            packing_batch="OV W 0999", pallet_no=77, classification="G",
            created_by=self.fx["users"]["shift_head"],
        )
        # البالة بتدخل المخزن بالتسليمات، ومن غير تسليم مش بتظهر في قايمة الفرش
        delivery = Delivery.objects.create(
            destination="STORE", created_by=self.fx["users"]["shift_head"],
        )
        DeliveryLine.objects.create(delivery=delivery, sack_group=group)
        return group

    def test_page_has_the_two_tiles(self):
        html = self._client().get("/entry/loading/sacks-local/").content.decode()
        self.assertIn("تحميل فرش", html)
        self.assertIn("تحميل بالتات مجهزة", html)
        self.assertIn('class="sl-tiles"', html)

    def test_floor_list_is_the_unprepared_sacks(self):
        group = self._floor_group()
        view = self._client().get("/entry/loading/sacks-local/").context
        numbers = [row["pallet_no"] for row in view["floor_rows"]]
        self.assertIn(group.pallet_no, numbers)
        prepared_bags = set(Preparation.objects.values_list("bag_id", flat=True))
        for row in view["floor_rows"]:
            group_row = SackGroup.objects.get(pallet_no=row["pallet_no"], packing_batch=row["batch"])
            self.assertNotIn(group_row.source_bag_id, prepared_bags)
            self.assertEqual(Decimal(str(row["tons"])), Decimal("0.5"))

    def test_prepared_pallets_show_the_available_per_batch(self):
        view = self._client().get("/entry/loading/sacks-local/").context
        rows = {row["batch"]: row for row in view["pallet_rows"]}
        self.assertIn("OV W 0127", rows)
        # 20 شيكارة × 25 كجم = نص طن
        self.assertEqual(Decimal(str(rows["OV W 0127"]["available_tons"])), Decimal("0.5"))
        self.assertEqual(rows["OV W 0127"]["sacks"], 20)

    def test_saving_a_floor_line_and_a_pallet_line_on_one_truck(self):
        group = self._floor_group()
        response = self._client().post("/entry/loading/sacks-local/", {
            "customer": str(Customer.objects.filter(is_active=True).first().pk),
            "car_number": "XYZ-9",
            "floor_pick": [str(group.pallet_no)],
            "pallet_batch": ["OV W 0127"],
            "pallet_qty": ["0.5"],
        })
        self.assertEqual(response.status_code, 302)
        loading = LocalLoading.objects.filter(section="sacks_local").order_by("-pk").first()
        rows = list(loading.rows.order_by("position"))
        self.assertEqual([row.loading_type for row in rows], ["فرش", "بالتات"])
        self.assertEqual(rows[0].numbers, str(group.pallet_no))
        self.assertEqual(rows[0].quantity, Decimal("0.50"))
        self.assertEqual(rows[1].batch, "OV W 0127")
        self.assertEqual(rows[1].quantity, Decimal("0.5"))

    def test_a_pallet_quantity_above_the_available_is_refused(self):
        before = LocalLoadingRow.objects.count()
        self._client().post("/entry/loading/sacks-local/", {
            "customer": str(Customer.objects.filter(is_active=True).first().pk),
            "pallet_batch": ["OV W 0127"],
            "pallet_qty": ["5"],
        })
        self.assertEqual(LocalLoadingRow.objects.count(), before)

    def test_the_loaded_pallet_quantity_leaves_the_available(self):
        self._client().post("/entry/loading/sacks-local/", {
            "customer": str(Customer.objects.filter(is_active=True).first().pk),
            "pallet_batch": ["OV W 0127"],
            "pallet_qty": ["0.5"],
        })
        view = self._client().get("/entry/loading/sacks-local/").context
        rows = {row["batch"]: row for row in view["pallet_rows"]}
        self.assertEqual(Decimal(str(rows["OV W 0127"]["available_tons"])), Decimal("0"))
        self.assertEqual(Decimal(str(rows["OV W 0127"]["loaded_tons"])), Decimal("0.5"))

    def test_a_partly_prepared_pallet_keeps_its_remainder_on_the_floor(self):
        group = self._floor_group()          # 20 شيكارة على البالة
        bag = group.source_bag
        Preparation.objects.create(
            bag=bag, section="sacks_local", packing_batch=group.packing_batch,
            sacks_count=8, created_by=self.fx["users"]["shift_head"],
        )
        view = self._client().get("/entry/loading/sacks-local/").context
        row = next(r for r in view["floor_rows"] if r["pallet_no"] == group.pallet_no)
        # اتجهّز 8، فالباقي 12 شيكارة = 0.3 طن
        self.assertEqual(row["sacks"], 12)
        self.assertEqual(Decimal(str(row["tons"])), Decimal("0.3"))
        batches = {r["batch"]: r for r in view["pallet_rows"]}
        self.assertEqual(batches[group.packing_batch]["sacks"], 8)
        self.assertEqual(Decimal(str(batches[group.packing_batch]["available_tons"])), Decimal("0.2"))

    def test_the_same_ton_can_be_prepared_on_more_than_one_line(self):
        group = self._floor_group()          # 20 شيكارة
        bag = group.source_bag
        Preparation.objects.create(
            bag=bag, section="sacks_local", packing_batch=group.packing_batch,
            sacks_count=8, created_by=self.fx["users"]["shift_head"],
        )
        Preparation.objects.create(
            bag=bag, section="sacks_local", packing_batch=group.packing_batch,
            sacks_count=12, created_by=self.fx["users"]["shift_head"],
        )
        self.assertEqual(Preparation.objects.filter(bag=bag).count(), 2)
        view = self._client().get("/entry/loading/sacks-local/").context
        batches = {r["batch"]: r for r in view["pallet_rows"]}
        self.assertEqual(batches[group.packing_batch]["sacks"], 20)
        self.assertEqual(Decimal(str(batches[group.packing_batch]["available_tons"])), Decimal("0.5"))
        # اتجهّزت بالكامل → مش بتظهر في قايمة الفرش
        self.assertNotIn(group.pallet_no, [r["pallet_no"] for r in view["floor_rows"]])

    def test_a_floor_pallet_disappears_from_the_floor_list_once_loaded(self):
        group = self._floor_group()
        self._client().post("/entry/loading/sacks-local/", {
            "customer": str(Customer.objects.filter(is_active=True).first().pk),
            "floor_pick": [str(group.pallet_no)],
        })
        view = self._client().get("/entry/loading/sacks-local/").context
        self.assertNotIn(group.pallet_no, [row["pallet_no"] for row in view["floor_rows"]])
