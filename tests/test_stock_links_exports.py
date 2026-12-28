"""الأرصدة والمخزون: بطاقات التصنيفات اللي بتفتح جداول، وتصدير إكسيل وPDF."""

import io
from urllib.parse import quote
from decimal import Decimal

from django.test import TestCase
from openpyxl import load_workbook

from dcp.models import Bag, DeliveryLine, SackGroup
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class StockLinksAndExportsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def _client(self):
        return client_for(self.fx["users"]["admin"])

    def _floor_bags(self):
        delivered = set(DeliveryLine.objects.exclude(bag=None).values_list("bag_id", flat=True))
        packed = set(SackGroup.objects.values_list("source_bag_id", flat=True))
        return Bag.objects.exclude(pk__in=delivered | packed)

    def test_classification_cards_filter_the_section_table(self):
        html = self._client().get("/stock/floor-bags/").content.decode()
        for cls in self._floor_bags().values_list("classification", flat=True).distinct():
            self.assertIn(f'href="?cls={cls}"', html)

    def test_floor_bag_detail_lists_the_available_bags_with_date_and_shift(self):
        cls = self._floor_bags().values_list("classification", flat=True).distinct()[0]
        view = self._client().get(f"/stock/floor-bags/{cls}/").context
        self.assertEqual(view["rows_count"], self._floor_bags().filter(classification=cls).count())
        self.assertEqual(list(view["columns"]),
                         ["رقم البجزة", "C", "التصنيف", "تاريخ الإنتاج", "الوردية",
                          "الوزن (كجم)", "السايلو", "الباتش"])
        bag = self._floor_bags().filter(classification=cls).select_related("report").first()
        row = [row for row in view["rows"] if row[0] == bag.number][0]
        self.assertEqual(row[2], cls)
        self.assertEqual(row[3], bag.report.date.strftime("%d/%m/%Y"))
        self.assertEqual(row[4], bag.report.shift_group)

    def test_sack_rows_link_to_their_own_batch_detail(self):
        group = SackGroup.objects.exclude(
            pk__in=DeliveryLine.objects.exclude(sack_group=None).values_list("sack_group_id", flat=True)
        ).first()
        html = self._client().get("/stock/floor-sacks/").content.decode()
        self.assertIn(f'href="/stock/floor-sacks/{quote(group.packing_batch)}/"', html)
        view = self._client().get(f"/stock/floor-sacks/{quote(group.packing_batch)}/").context
        self.assertTrue(view["rows"])
        self.assertEqual(view["rows"][0][0], group.packing_batch)

    def test_every_number_table_exports_to_excel_and_pdf(self):
        for table in ("floor-bags", "floor-sacks", "store-bags", "store-sacks",
                      "balances", "local", "orders", "entries", "exits",
                      "floor-kansa", "floor-industrial", "floor-industrial-issues"):
            xlsx = self._client().get(f"/stock/export/{table}/xlsx/")
            self.assertEqual(xlsx.status_code, 200, table)
            self.assertEqual(xlsx["Content-Type"], XLSX, table)
            self.assertTrue(xlsx.content.startswith(b"PK"), table)
            pdf = self._client().get(f"/stock/export/{table}/pdf/")
            self.assertEqual(pdf.status_code, 200, table)
            self.assertEqual(pdf["Content-Type"], "application/pdf", table)
            self.assertTrue(pdf.content.startswith(b"%PDF"), table)

    def test_detail_page_export_uses_the_same_rows_as_the_screen(self):
        cls = self._floor_bags().values_list("classification", flat=True).distinct()[0]
        rows = self._client().get(f"/stock/floor-bags/{cls}/").context["rows"]
        response = self._client().get(f"/stock/export/floor-bags/xlsx/?key={cls}")
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(io.BytesIO(response.content)).active
        header = [cell.value for cell in sheet[3]]
        self.assertEqual(header[0], "رقم البجزة")
        body = [[cell.value for cell in row] for row in sheet.iter_rows(min_row=4) if row[0].value is not None]
        self.assertEqual(len(body), len(rows))

    def test_orders_export_follows_the_state_and_the_search(self):
        client = self._client()
        view = client.get("/orders/", {"state": "preparing"}).context
        response = client.get("/stock/export/orders/xlsx/?state=preparing")
        sheet = load_workbook(io.BytesIO(response.content)).active
        body = [row for row in sheet.iter_rows(min_row=4) if row[0].value is not None]
        self.assertEqual(len(body), len(view["orders_visible"]))
        self.assertTrue(body)

    def test_unknown_table_or_section_is_404(self):
        self.assertEqual(self._client().get("/stock/export/nope/xlsx/").status_code, 404)
        self.assertEqual(self._client().get("/stock/floor-bags/ZZZ/").status_code, 200)
        self.assertEqual(self._client().get("/stock/nope/G/").status_code, 404)
