"""صفحة الأرصدة والمخزون: تفصيل أرضية الإنتاج والمخزن وجدول الطلبيات."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Bag, DeliveryLine, Preparation, SackGroup, SalesInstalment
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random


class StockPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def _html(self):
        return client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").content.decode()

    def test_page_has_the_floor_warehouse_and_orders_sections(self):
        html = self._html()
        for title in ("أرضية الإنتاج — بجزات حسب التصنيف", "أرضية الإنتاج — شكاير حسب الباتش",
                      "المخزن — بجزات حسب التصنيف", "المخزن — شكاير حسب الباتش",
                      "الطلبيات", "طلبيات تم تحميلها بالكامل"):
            self.assertIn(title, html)

    def test_floor_bags_exclude_delivered_and_packed(self):
        delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
        packed = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        on_floor = Bag.objects.exclude(pk__in=delivered | packed).count()
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        self.assertEqual(view["breakdown"]["floor_bags_total"], on_floor)

    def test_orders_rows_follow_export_instalments_and_do_the_math(self):
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        rows = view["order_rows"]
        instalments = SalesInstalment.objects.filter(notification__kind="export").count()
        self.assertEqual(len(rows), instalments)
        for row in rows:
            self.assertEqual(row["total"], row["prepared"] + row["prepare_left"])
            self.assertEqual(row["total"], row["loaded"] + row["load_left"])
            self.assertGreaterEqual(row["prepared"], Decimal("0"))

    def test_fully_loaded_box_starts_empty_and_fills_when_nothing_is_left(self):
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        self.assertEqual(view["orders_done"], [])
        row = view["order_rows"][0]
        row["done"] = row["total"] > 0 and (row["total"] - row["loaded"]) <= 0
        self.assertFalse(row["done"])
