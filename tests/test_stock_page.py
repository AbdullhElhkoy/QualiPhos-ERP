"""الأرصدة والمخزون: صفحة مربعات، وكل مربع بيفتح صفحة القسم اللي يخصه."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Bag, DeliveryLine, LocalLoading, SackGroup, SalesInstalment
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random

TILE_KEYS = ["floor-bags", "floor-sacks", "floor-kansa", "floor-industrial",
             "store-bags", "store-sacks", "orders", "local"]


class StockPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def _client(self):
        return client_for(self.fx["users"]["admin"])

    def test_page_is_a_grid_of_eight_boxes_each_opening_its_own_page(self):
        html = self._client().get("/entry/warehouse/").content.decode()
        self.assertIn("الأرصدة والمخزون", html)
        for key in TILE_KEYS:
            if key == "orders":
                self.assertIn('href="/orders/"', html)
            else:
                self.assertIn(f'href="/stock/{key}/"', html)
        # مفيش جداول على الصفحة نفسها: كل حاجة جوه المربعات
        self.assertNotIn("اسم الطلبية", html)
        self.assertNotIn("<table", html)

    def test_tiles_carry_the_same_numbers_as_the_sections(self):
        view = self._client().get("/entry/warehouse/").context
        tiles = {tile["key"]: tile for tile in view["tiles"]}
        delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
        packed = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        floor = Bag.objects.exclude(pk__in=delivered | packed).count()
        self.assertEqual(tiles["floor-bags"]["count"], f"{floor} بجزة")
        self.assertEqual(tiles["store-bags"]["count"], f"{Bag.objects.filter(pk__in=delivered).count()} بجزة")
        self.assertEqual(tiles["orders"]["count"],
                         f"{SalesInstalment.objects.filter(notification__kind='export').count()} طلبية")
        self.assertEqual(tiles["local"]["count"], f"{LocalLoading.objects.count()} قائمة")

    def test_every_section_page_opens_and_shows_its_own_content(self):
        titles = {
            "floor-bags": "أرضية الإنتاج — بجزات حسب التصنيف",
            "floor-sacks": "أرضية الإنتاج — شكاير حسب الباتش",
            "floor-kansa": "أرضية الإنتاج — بجزات الكنسة",
            "floor-industrial": "بجزات الصناعى",
            "industrial-floor": "بجزات الصناعى — أرضية الإنتاج",
            "industrial-store": "بجزات الصناعى — رصيد المخزن",
            "store-bags": "المخزن — بجزات حسب التصنيف",
            "store-sacks": "المخزن — شكاير حسب الباتش",
            "local": "تحميلات المحلى",
        }
        for key, title in titles.items():
            response = self._client().get(f"/stock/{key}/")
            self.assertEqual(response.status_code, 200, key)
            self.assertEqual(response.context["title"], title, key)
            self.assertIn(title, response.content.decode(), key)

    def test_floor_bags_section_lists_the_available_bags_with_class_filter(self):
        view = self._client().get("/stock/floor-bags/").context
        self.assertEqual(list(view["columns"]),
                         ["رقم البجزة", "C", "التصنيف", "تاريخ الإنتاج", "الوردية",
                          "الوزن (كجم)", "السايلو", "الباتش"])
        self.assertTrue(view["rows"])
        cls = view["classes"][0]["label"]
        filtered = self._client().get("/stock/floor-bags/", {"cls": cls}).context
        self.assertEqual(filtered["rows"], [row for row in view["rows"] if row[2] == cls])

    def test_local_section_keeps_its_weights(self):
        view = self._client().get("/stock/local/").context
        self.assertEqual(len(view["local_rows"]), LocalLoading.objects.count())
        self.assertEqual(view["local_net_tons"], Decimal("30"))

    def test_kansa_and_industrial_pages_carry_their_own_rows(self):
        from dcp.models import ChurchBagProduction, ChurchIndustrialConversion
        kansa = self._client().get("/stock/floor-kansa/").context
        self.assertEqual(len(kansa["kansa_rows"]), ChurchBagProduction.objects.count())
        self.assertTrue(kansa["kansa_rows"])
        labels = [label for label, _value in kansa["summary"]]
        self.assertEqual(labels, ["إنتاج الكنسة", "دخل التدوير", "صرف لمصنع الحمض", "المتاح على الأرضية"])
        floor = self._client().get("/stock/industrial-floor/").context
        self.assertEqual(len(floor["conversion_rows"]), ChurchIndustrialConversion.objects.count())
        self.assertTrue(floor["conversion_rows"])
        self.assertIn("إنتاج الصناعى", [label for label, _value in floor["summary"]])

    def test_the_three_removed_boxes_are_off_the_grid(self):
        html = self._client().get("/entry/warehouse/").content.decode()
        for key in ("balances", "entries", "exits"):
            self.assertNotIn(f'href="/stock/{key}/"', html)
        # صفحاتهم لسه بتفتح لحد ما يتقرر مكان محتوى أرصدة المخزن
        self.assertEqual(self._client().get("/stock/balances/").status_code, 200)

    def test_industrial_box_is_a_hub_with_floor_and_warehouse_inside(self):
        hub = self._client().get("/stock/floor-industrial/").context
        self.assertEqual(hub["title"], "بجزات الصناعى")
        self.assertEqual([tile["key"] for tile in hub["hub_tiles"]], ["industrial-floor", "industrial-store"])
        html = self._client().get("/stock/floor-industrial/").content.decode()
        self.assertIn('href="/stock/industrial-floor/"', html)
        self.assertIn('href="/stock/industrial-store/"', html)
        floor = self._client().get("/stock/industrial-floor/").context
        store = self._client().get("/stock/industrial-store/").context
        self.assertEqual(floor["title"], "بجزات الصناعى — أرضية الإنتاج")
        self.assertEqual(store["title"], "بجزات الصناعى — رصيد المخزن")
        self.assertTrue(floor["conversion_rows"])
        self.assertTrue(store["issue_rows"])

    def test_unknown_section_is_404(self):
        self.assertEqual(self._client().get("/stock/nope/").status_code, 404)
