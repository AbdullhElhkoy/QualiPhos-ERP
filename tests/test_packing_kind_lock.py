"""قفل نوع التعبئة: طن متعبّى محلي ما يتجهّزش تصدير، والعكس."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Delivery, DeliveryLine, PackingBatch, Preparation, SackGroup
from dcp.services import packing_side
from dcp.services import preparation as service
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class PackingKindLockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def setUp(self):
        # بالة متعبّاة محلي على طن لسه ما اتجهّزش خالص
        self.local_bag = self.fx["bags"][8]
        with frozen_time():
            SackGroup.objects.create(
                source_bag=self.local_bag, sacks_count=40,
                weight_per_sack_kg=Decimal("25.00"),
                packing_batch="OV W 0127", pallet_no=2,
                classification="G", created_by=self.fx["users"]["shift_head"],
            )

    def _export_notice(self):
        _no, _pi, notification, instalment, problems = service.resolve_notice(
            service._info("sacks_export"), {"notice": "1", "pi": "G115"}
        )
        self.assertEqual(problems, [])
        return notification, instalment

    def test_local_packed_ton_is_refused_for_export(self):
        notification, instalment = self._export_notice()
        rows, problems = service.validate_rows(
            "sacks_export",
            [{"ton": str(self.local_bag.number), "code": "", "sacks": "40"}],
            instalment, notification,
        )
        self.assertEqual(rows, [])
        self.assertTrue(any("متعبّى محلي" in p for p in problems), problems)
        self.assertFalse(Preparation.objects.filter(bag=self.local_bag).exists())

    def test_export_packed_ton_is_refused_for_local(self):
        export_bag = self.fx["bags"][2]  # بالة تصدير على OV W 1126
        rows, problems = service.validate_rows(
            "sacks_local",
            [{"ton": str(export_bag.number), "code": "", "sacks": "40"}],
            None, None,
        )
        self.assertEqual(rows, [])
        self.assertTrue(any("متعبّى تصدير" in p for p in problems), problems)

    def test_the_wrong_kind_ton_is_marked_in_the_offered_list(self):
        client = client_for(self.fx["users"]["shift_head"], language="ar", theme="light")
        client.raise_request_exception = True
        with frozen_time():
            response = client.get("/entry/preparation/sacks_export/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn('"side": "local"', body)
        self.assertIn('"side": "export"', body)

    def _switch(self, group, target, user=None):
        client = client_for(user or self.fx["users"]["dept_head"], language="ar", theme="light")
        with frozen_time():
            return client.post(
                "/packing/sacks-data/local/",
                {"switch": str(group.pk)},
            )

    def test_the_switch_moves_the_side_and_preparation_follows(self):
        group = SackGroup.objects.get(source_bag=self.local_bag)
        self.assertEqual(packing_side.sacks_side(group), packing_side.LOCAL)
        response = self._switch(group, packing_side.EXPORT)
        self.assertEqual(response.status_code, 302)
        group.refresh_from_db()
        self.assertEqual(group.side, packing_side.EXPORT)
        self.assertEqual(packing_side.sacks_side(group), packing_side.EXPORT)
        notification, instalment = self._export_notice()
        rows, problems = service.validate_rows(
            "sacks_export",
            [{"ton": str(self.local_bag.number), "code": "", "sacks": "40"}],
            instalment, notification,
        )
        self.assertFalse([p for p in problems if "متعبّى" in p], problems)

    def test_the_batch_edit_cannot_flip_the_side(self):
        group = SackGroup.objects.get(source_bag=self.local_bag)
        group.side = packing_side.LOCAL
        group.packing_batch = "OV W 1126"  # باتش تصدير
        group.save(update_fields=["side", "packing_batch"])
        self.assertEqual(packing_side.sacks_side(group), packing_side.LOCAL)

    def test_a_posted_bypass_is_refused(self):
        client = client_for(self.fx["users"]["shift_head"], language="ar", theme="light")
        before = Preparation.objects.count()
        with frozen_time():
            response = client.post(
                "/entry/preparation/sacks_export/",
                {
                    "notice": "1", "pi": "G115",
                    "row_ton": [str(self.local_bag.number)],
                    "row_code": [""],
                    "row_sacks": ["40"],
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("متعبّى محلي", response.content.decode())
        self.assertEqual(Preparation.objects.count(), before)


class SacksClassifyTableTests(TestCase):
    """شاشة تغيير نوع الطن: جدول أطنان، كل صف بيتحقق ويتحفظ لوحده."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def setUp(self):
        from dcp.models import SalesInstalment

        self.export_code = (
            SalesInstalment.objects.filter(batch_no__gt="")
            .values_list("batch_no", flat=True)
            .first()
        )
        self.local_code = PackingBatch.objects.get(kind="local").code
        self.bag_a = self.fx["bags"][8]
        self.bag_b = self.fx["bags"][9]
        with frozen_time():
            for index, bag in enumerate((self.bag_a, self.bag_b), start=4):
                SackGroup.objects.create(
                    source_bag=bag, sacks_count=40,
                    weight_per_sack_kg=Decimal("25.00"),
                    packing_batch=self.local_code, pallet_no=index,
                    classification="G", created_by=self.fx["users"]["shift_head"],
                )

    def _post(self, rows):
        client = client_for(self.fx["users"]["dept_head"], language="ar", theme="light")
        payload = {
            "row_ton": [row[0] for row in rows],
            "row_code": [row[1] for row in rows],
            "row_side": [row[2] for row in rows],
            "row_batch": [row[3] for row in rows],
        }
        with frozen_time():
            return client.post("/packing/sacks-data/side/", payload)

    def test_the_table_starts_with_rows_and_grows_by_script(self):
        client = client_for(self.fx["users"]["dept_head"], language="ar", theme="light")
        with frozen_time():
            response = client.get("/packing/sacks-data/side/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("تغيير نوع الطن", body)
        self.assertIn('name="row_ton"', body)
        self.assertIn("cls-row", body)
        self.assertIn("addRow", body)  # الصف بيزيد لوحده

    def test_several_rows_save_in_one_submit(self):
        response = self._post([
            (str(self.bag_a.number), "", "export", self.export_code),
            (str(self.bag_b.number), "", "export", self.export_code),
        ])
        self.assertEqual(response.status_code, 200)
        a = SackGroup.objects.get(source_bag=self.bag_a)
        b = SackGroup.objects.get(source_bag=self.bag_b)
        self.assertEqual(a.side, packing_side.EXPORT)
        self.assertEqual(b.side, packing_side.EXPORT)
        self.assertEqual(a.packing_batch, self.export_code)

    def test_one_bad_row_does_not_lose_the_good_ones(self):
        response = self._post([
            (str(self.bag_a.number), "", "export", self.export_code),
            (str(self.bag_b.number), "", "export", self.local_code),
        ])
        body = response.content.decode()
        self.assertIn("مش من باتشات التصدير", body)
        a = SackGroup.objects.get(source_bag=self.bag_a)
        b = SackGroup.objects.get(source_bag=self.bag_b)
        self.assertEqual(a.side, packing_side.EXPORT)
        self.assertEqual(b.side, "")

    def test_both_directions_in_one_table(self):
        SackGroup.objects.filter(source_bag=self.bag_b).update(
            side=packing_side.EXPORT, packing_batch=self.export_code
        )
        response = self._post([
            (str(self.bag_a.number), "", "export", self.export_code),
            (str(self.bag_b.number), "", "local", self.local_code),
        ])
        self.assertEqual(response.status_code, 200)
        a = SackGroup.objects.get(source_bag=self.bag_a)
        b = SackGroup.objects.get(source_bag=self.bag_b)
        self.assertEqual(a.side, packing_side.EXPORT)
        self.assertEqual(b.side, packing_side.LOCAL)

    def test_a_delivered_ton_is_refused_in_its_row(self):
        group = SackGroup.objects.get(source_bag=self.bag_a)
        with frozen_time():
            delivery = Delivery.objects.create(
                report=self.fx["reports"]["now"], destination="STORE",
                customer=self.fx["customer"], created_by=self.fx["users"]["shift_head"],
            )
            DeliveryLine.objects.create(delivery=delivery, sack_group=group)
        response = self._post([
            (str(self.bag_a.number), "", "export", self.export_code),
            (str(self.bag_b.number), "", "export", self.export_code),
        ])
        body = response.content.decode()
        self.assertIn("اتسلّمت", body)
        self.assertEqual(SackGroup.objects.get(source_bag=self.bag_a).side, "")
        self.assertEqual(SackGroup.objects.get(source_bag=self.bag_b).side, packing_side.EXPORT)

    def test_a_prepared_ton_is_refused(self):
        with frozen_time():
            Preparation.objects.create(
                bag=self.bag_a, section="sacks_local", packing_batch=self.local_code,
                sacks_count=10, report=self.fx["reports"]["now"],
                created_by=self.fx["users"]["shift_head"],
            )
        response = self._post([(str(self.bag_a.number), "", "export", self.export_code)])
        body = response.content.decode()
        self.assertIn("متجهّز", body)
        self.assertIn("يتشال من التجهيز الأول", body)
        self.assertEqual(SackGroup.objects.get(source_bag=self.bag_a).side, "")

    def test_a_posted_bypass_with_a_bad_side_is_refused(self):
        response = self._post([(str(self.bag_a.number), "", "whatever", self.export_code)])
        self.assertIn("اختار النوع", response.content.decode())
        self.assertEqual(SackGroup.objects.get(source_bag=self.bag_a).side, "")


class PreparationDeleteTests(TestCase):
    """حذف طن من التجهيز: رئيس القسم بس، ولسه ما اتحمّلش واتسلّمش."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _prep(self, bag):
        return Preparation.objects.create(
            bag=bag, section="sacks_local", packing_batch="OV W 0127", sacks_count=10,
            report=self.fx["reports"]["now"], created_by=self.fx["users"]["shift_head"],
        )

    def _post(self, prep, user):
        client = client_for(self.fx["users"][user], language="ar", theme="light")
        with frozen_time():
            return client.post(f"/entry/preparation/{prep.pk}/delete/")

    def test_the_head_deletes_an_unloaded_ton_and_it_returns_to_normal(self):
        bag = self.fx["bags"][8]
        with frozen_time():
            SackGroup.objects.create(
                source_bag=bag, sacks_count=40, weight_per_sack_kg=Decimal("25.00"),
                packing_batch=PackingBatch.objects.get(kind="local").code,
                pallet_no=5, classification="G", created_by=self.fx["users"]["shift_head"],
            )
            prep = self._prep(bag)
        response = self._post(prep, "dept_head")
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Preparation.objects.filter(pk=prep.pk).exists())
        # الطن وبالته وباتشه زي ما هما
        bag.refresh_from_db()
        group = SackGroup.objects.get(source_bag=bag)
        self.assertEqual(group.sacks_count, 40)
        self.assertTrue(group.packing_batch)
        # ورجع قابل للتغيير من شاشة النوع
        ok, message = packing_side.change_ton(
            bag, group, packing_side.EXPORT,
            __import__("dcp.models", fromlist=["SalesInstalment"]).SalesInstalment.objects
            .filter(batch_no__gt="").values_list("batch_no", flat=True).first(),
        )
        self.assertTrue(ok, message)

    def test_a_non_head_is_refused_and_sees_no_button(self):
        prep = self._prep(self.fx["bags"][8])
        response = self._post(prep, "shift_head")
        # الميدلوير بيرفض قبل الـview أصلاً — 403، أو 302 لو وصل للـview
        self.assertIn(response.status_code, (302, 403))
        self.assertTrue(Preparation.objects.filter(pk=prep.pk).exists())
        client = client_for(self.fx["users"]["shift_head"], language="ar", theme="light")
        with frozen_time():
            page = client.get("/entry/preparation/sacks_local/")
        self.assertNotIn(f"/entry/preparation/{prep.pk}/delete/", page.content.decode())

    def test_a_loaded_ton_is_refused(self):
        bag = self.fx["bags"][8]
        with frozen_time():
            prep = self._prep(bag)
            loading = __import__("dcp.models", fromlist=["Loading"]).Loading.objects.create(
                report=self.fx["reports"]["now"], loading_type="DOMESTIC",
                created_by=self.fx["users"]["shift_head"],
            )
            __import__("dcp.models", fromlist=["LoadingLine"]).LoadingLine.objects.create(
                loading=loading, bag=bag
            )
        response = self._post(prep, "dept_head")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Preparation.objects.filter(pk=prep.pk).exists())

    def test_a_delivered_ton_is_refused(self):
        bag = self.fx["bags"][8]
        with frozen_time():
            prep = self._prep(bag)
            delivery = Delivery.objects.create(
                report=self.fx["reports"]["now"], destination="STORE",
                customer=self.fx["customer"], created_by=self.fx["users"]["shift_head"],
            )
            DeliveryLine.objects.create(delivery=delivery, bag=bag)
        response = self._post(prep, "dept_head")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Preparation.objects.filter(pk=prep.pk).exists())
