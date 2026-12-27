"""صفحة الأرصدة والمخزون: تفصيل أرضية الإنتاج والمخزن ومربعات الطلبيات وتحميلات المحلى."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Bag, DeliveryLine, LocalLoading, SackGroup, SalesInstalment
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random

ORDER_LABELS = ["كل الطلبيات", "لم تبدأ", "قيد التجهيز", "جاهزة للتحميل", "قيد التحميل",
                "تم التحميل", "بحث عن طلبية"]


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
                      "متابعة طلبيات التصدير", "تحميلات المحلى"):
            self.assertIn(title, html)
        for label in ORDER_LABELS:
            self.assertIn(label, html)

    def test_orders_section_is_the_boxes_only_with_no_table_under_them(self):
        html = self._html()
        self.assertNotIn("اسم الطلبية", html)
        self.assertNotIn("المتبقي من التحميل", html)

    def test_each_order_box_links_to_the_orders_page_with_its_state(self):
        html = self._html()
        for key in ("all", "not_started", "preparing", "ready", "loading", "loaded"):
            self.assertIn(f'/orders/?state={key}', html)
        self.assertIn('href="/orders/"', html)

    def test_floor_bags_exclude_delivered_and_packed(self):
        delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
        packed = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        on_floor = Bag.objects.exclude(pk__in=delivered | packed).count()
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        self.assertEqual(view["breakdown"]["floor_bags_total"], on_floor)

    def test_boxes_carry_the_count_and_the_tons_of_their_own_orders(self):
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        boxes = {box["key"]: box for box in view["order_boxes"]}
        self.assertEqual(list(boxes), ["all", "not_started", "preparing", "ready", "loading", "loaded"])
        instalments = SalesInstalment.objects.filter(notification__kind="export")
        self.assertEqual(boxes["all"]["count"], instalments.count())
        self.assertEqual(
            boxes["all"]["tons"],
            sum((inst.quantity for inst in instalments), Decimal("0")),
        )
        self.assertEqual(
            sum(boxes[key]["count"] for key in boxes if key != "all"),
            boxes["all"]["count"],
        )

    def test_local_loading_box_shows_the_list_with_its_weights(self):
        view = client_for(self.fx["users"]["admin"]).get("/entry/warehouse/").context
        rows = view["local_rows"]
        self.assertEqual(len(rows), LocalLoading.objects.count())
        row = rows[0]
        self.assertEqual(row["customer"], "عميل محلي")
        self.assertEqual(row["car"], "ABC-123")
        self.assertEqual(row["broom"], Decimal("20000.00"))
        self.assertEqual(row["pallets"], Decimal("10000.00"))
        self.assertEqual(row["gross"], Decimal("31500.00"))
        self.assertEqual(row["net"], Decimal("30000.00"))
        self.assertEqual(view["local_net_tons"], Decimal("30"))
        self.assertIn("تحميلات المحلى", self._html())
