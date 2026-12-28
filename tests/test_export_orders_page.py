"""متابعة طلبيات التصدير: المربعات السبعة، الجدول، والبحث عن طلبية برقمها."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Preparation, SalesInstalment
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random

STATES = ["not_started", "preparing", "ready", "loading", "loaded"]


class ExportOrdersPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def _get(self, params=None):
        return client_for(self.fx["users"]["admin"]).get("/orders/", params or {})

    def test_page_has_the_seven_boxes_and_the_table(self):
        html = self._get().content.decode()
        for label in ("كل الطلبيات", "لم تبدأ", "قيد التجهيز", "جاهزة للتحميل", "قيد التحميل",
                      "تم التحميل"):
            self.assertIn(label, html)
        self.assertIn("اسم الطلبية", html)
        self.assertIn("المتبقي من التحميل", html)
        # مربع البحث جوّه كارت الطلبيات اللي فيه الجدول، مش كارت لوحده فوق
        self.assertIn('class="cb-search"', html)
        self.assertIn("رقم الإخطار أو اسم العميل أو الباتش", html)
        self.assertGreater(html.index('class="cb-search"'), html.index(">الطلبيات</h2>"))

    def test_each_tile_opens_its_own_state_page(self):
        html = self._get().content.decode()
        client = client_for(self.fx["users"]["admin"])
        for key in ["all", *STATES]:
            self.assertIn(f"/orders/{key}/", html)
            resp = client.get(f"/orders/{key}/")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.context["orders_state"], key)
            for row in resp.context["orders_visible"]:
                if key != "all":
                    self.assertEqual(row["state"], key)
        self.assertEqual(client.get("/orders/nope/").status_code, 404)

    def test_orders_rows_follow_export_instalments_and_do_the_math(self):
        view = self._get().context
        rows = view["order_rows"]
        instalments = SalesInstalment.objects.filter(notification__kind="export").count()
        self.assertEqual(len(rows), instalments)
        for row in rows:
            self.assertEqual(row["total"], row["prepared"] + row["prepare_left"])
            self.assertEqual(row["total"], row["loaded"] + row["load_left"])
            self.assertGreaterEqual(row["prepared"], Decimal("0"))

    def test_every_order_lands_in_exactly_one_state(self):
        rows = self._get().context["order_rows"]
        for row in rows:
            self.assertIn(row["state"], STATES)
            if row["state"] == "loaded":
                self.assertTrue(row["total"] > 0 and row["load_left"] <= 0)
            elif row["state"] == "loading":
                self.assertTrue(row["loaded"] > 0 and row["load_left"] > 0)
            elif row["state"] == "ready":
                self.assertTrue(row["total"] > 0 and row["prepare_left"] <= 0 and row["loaded"] == 0)
            elif row["state"] == "preparing":
                self.assertTrue(row["prepared"] > 0 and row["prepare_left"] > 0)
            else:
                self.assertTrue(row["prepared"] == 0 and row["loaded"] == 0)

    def test_state_box_filters_the_table(self):
        all_rows = self._get().context["order_rows"]
        self.assertTrue(all_rows)
        for key in STATES:
            view = self._get({"state": key}).context
            self.assertEqual(view["orders_state"], key)
            self.assertEqual(view["orders_visible"], [row for row in all_rows if row["state"] == key])
        self.assertEqual(self._get({"state": "nope"}).context["orders_state"], "all")

    def test_search_finds_one_order_by_client_and_by_batch(self):
        rows = self._get().context["order_rows"]
        first = rows[0]
        client_name = first["label"].split("—")[-1].strip()
        found = self._get({"q": client_name}).context["orders_visible"]
        self.assertTrue(found)
        self.assertTrue(all(client_name in row["label"] for row in found))
        by_batch = self._get({"q": first["batch"]}).context["orders_visible"]
        self.assertIn(first["label"], [row["label"] for row in by_batch])
        self.assertEqual(self._get({"q": "لا-يوجد-كذا"}).context["orders_visible"], [])

    def test_search_opens_the_batch_detail_with_bags_and_people(self):
        rows = self._get().context["order_rows"]
        first = rows[0]
        view = self._get({"q": str(first["label"].split()[2])}).context
        self.assertTrue(view["order_detail"])
        for batch in view["order_detail"]:
            self.assertEqual(batch["total"], batch["prepared"] + batch["prepare_left"])
            for line in batch["prep_lines"]:
                self.assertIn(line["classification"], {"G", "Y", "GY", "B", "W", "R", "—"})
                self.assertTrue(line["who"])
                self.assertIsNotNone(line["when"])
        prepared_rows = sum(len(batch["prep_lines"]) for batch in view["order_detail"])
        self.assertEqual(prepared_rows, Preparation.objects.filter(
            instalment__notification__kind="export",
        ).count())

    def test_no_phone_column_anywhere(self):
        html = self._get().content.decode()
        self.assertNotIn("تليفون", html)
        self.assertNotIn("Phone", html)
