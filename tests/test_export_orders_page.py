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

    def test_hub_is_the_six_tiles_only(self):
        html = self._get().content.decode()
        for label in ("كل الطلبيات", "طلبيات لم تبدأ", "طلبيات قيد التجهيز",
                      "طلبيات تم تجهيزها", "طلبيات قيد التحميل", "طلبيات تم تحميلها"):
            self.assertIn(label, html)
        # الصفحة الرئيسية مربعات بس: مفيش جدول ولا بحث ولا تصدير تحتها
        self.assertIn('class="cb-states"', html)
        self.assertNotIn("<table", html)
        self.assertNotIn('class="cb-search"', html)
        self.assertNotIn('class="cb-export"', html)
        self.assertNotIn("اسم الطلبية", html)

    def test_each_tile_opens_its_own_state_page(self):
        html = self._get().content.decode()
        client = client_for(self.fx["users"]["admin"])
        # مربع «كل الطلبيات» بيفتح الصفحة الأم نفسها، والباقي كل واحد على صفحته
        self.assertIn('href="/orders/"', html)
        for key in STATES:
            self.assertIn(f"/orders/{key}/", html)
        for key in ["all", *STATES]:
            resp = client.get(f"/orders/{key}/")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.context["orders_state"], key)
            for row in resp.context["orders_visible"]:
                if key != "all":
                    self.assertEqual(row["state"], key)
        self.assertEqual(client.get("/orders/nope/").status_code, 404)

    def test_state_page_lists_its_orders_numbered_oldest_first(self):
        client = client_for(self.fx["users"]["admin"])
        all_rows = self._get().context["order_rows"]
        # /orders/all/ هو الصفحة الأم نفسها (مربعات بس)
        hub_all = client.get("/orders/all/").content.decode()
        self.assertIn('class="cb-states"', hub_all)
        self.assertNotIn("<table", hub_all)
        for key in STATES:
            resp = client.get(f"/orders/{key}/")
            page = resp.content.decode()
            rows = resp.context["orders_visible"]
            # الأقدم للأحدث: أرقام الإخطارات بتزيد من فوق لتحت
            numbers = [row["number"] for row in rows]
            self.assertEqual(numbers, sorted(numbers))
            if not rows:
                self.assertIn("مفيش طلبيات في الحالة دي.", page)
                continue
            html_rows = page.split("<tbody>")[1].split("</tbody>")[0]
            self.assertEqual(html_rows.count("<tr>"), len(rows))
            # الترقيم يبدأ من 1 ويزيد واحد لكل صف
            for index, row in enumerate(rows, start=1):
                self.assertIn(f'<td class="num">{index}</td>', html_rows)
                self.assertIn(f'/orders/order/{row["instalment_id"]}/', html_rows)
            # الأعمدة الأربعة اللي طلبها، ورقم الإخطار هو اللينك
            for column in ("رقم الإخطار", "PI Number", "الباتش", "الكمية"):
                self.assertIn(column, page)
            self.assertIn(f'>{rows[0]["number"]}</a>', html_rows)

    def test_state_page_is_its_own_page_not_the_hub_scrolled_down(self):
        client = client_for(self.fx["users"]["admin"])
        hub = client.get("/orders/").content.decode()
        self.assertIn('class="cb-states"', hub)
        for key in STATES:
            resp = client.get(f"/orders/{key}/")
            page = resp.content.decode()
            # مفيش مربعات حالات فوق الجدول في صفحة الحالة
            self.assertNotIn('class="cb-states"', page)
            self.assertNotIn('class="cb-state ', page)
            # عنوان الصفحة هو اسم الحالة، وفيه لينك رجوع لكل الطلبيات
            label = resp.context["orders_state_label"]
            self.assertIn(f'<h1 class="dcp-h1">{label}</h1>', page)
            self.assertIn('class="cb-back" href="/orders/"', page)
            self.assertIn("شوف كل الطلبيات", page)
            self.assertIn('class="cb-statepage__figs"', page)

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

    def test_order_page_has_its_header_and_its_bags_with_dates_and_shifts(self):
        client = client_for(self.fx["users"]["admin"])
        rows = self._get().context["order_rows"]
        for row in rows:
            resp = client.get(f"/orders/order/{row['instalment_id']}/")
            self.assertEqual(resp.status_code, 200)
            view = resp.context
            self.assertEqual(view["order"]["instalment_id"], row["instalment_id"])
            # البجزات اللي في الصفحة = البجزات المتجهزة على الدفعة نفسها
            prepared = Preparation.objects.filter(instalment_id=row["instalment_id"])
            self.assertEqual(len(view["bags"]), prepared.count())
            self.assertEqual(
                sorted(bag["number"] for bag in view["bags"]),
                sorted(prep.bag.number for prep in prepared.select_related("bag")),
            )
            html = resp.content.decode()
            # بيانات الطلبية فوق الجدول
            for label in ("رقم الإخطار", "رقم الـ PI", "العميل", "الكمية الكلية",
                          "الكمية التي تم تحميلها", "الباتش"):
                self.assertIn(label, html)
            self.assertIn(str(row["number"]), html)
            self.assertIn(row["customer"], html)
            self.assertIn(row["batch"], html)
            if not view["bags"]:
                self.assertIn("مفيش بجزات متجهزة على الطلبية دي.", html)
                continue
            # أعمدة جدول البجزات، وكلها بعد بيانات الطلبية
            for column in ("الرقم", "رقم الـ C", "التصنيف", "تاريخ انتاجه", "وردية الإنتاج",
                           "تاريخ تجهيزه", "وردية التجهيز", "تاريخ تحميله", "وردية التحميل",
                           "القائم بالتحميل"):
                self.assertIn(column, html)
            self.assertLess(html.index("رقم الإخطار"), html.index("القائم بالتحميل"))
            for bag in view["bags"]:
                self.assertIsNotNone(bag["produced_on"])
                self.assertTrue(bag["produced_shift"])
                self.assertIsNotNone(bag["prepared_on"])
                self.assertTrue(bag["prepared_shift"])
                if bag["loaded_on"] is None:
                    self.assertEqual(bag["loaded_shift"], "")
                    self.assertEqual(bag["loader"], "")
                else:
                    self.assertTrue(bag["loaded_shift"])
                    self.assertTrue(bag["loader"])
        self.assertEqual(client.get("/orders/order/999999/").status_code, 404)

    def test_no_phone_column_anywhere(self):
        html = self._get().content.decode()
        self.assertNotIn("تليفون", html)
        self.assertNotIn("Phone", html)
