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


class SacksSideScreenTests(TestCase):
    """شاشة تغيير الجهة والباتش: بتعرض الحالة، وبتغيّر الجهة والباتش في حفظ واحد."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def setUp(self):
        from dcp.models import SalesInstalment
        self.export_code = (
            SalesInstalment.objects.filter(batch_no__gt="").values_list("batch_no", flat=True).first()
        )
        self.local_code = PackingBatch.objects.get(kind="local").code
        self.bag = self.fx["bags"][8]
        with frozen_time():
            self.group = SackGroup.objects.create(
                source_bag=self.bag, sacks_count=40,
                weight_per_sack_kg=Decimal("25.00"),
                packing_batch=self.local_code, pallet_no=3,
                classification="G", created_by=self.fx["users"]["shift_head"],
            )

    def _post(self, **data):
        client = client_for(self.fx["users"]["dept_head"], language="ar", theme="light")
        payload = {"ton": str(self.bag.number), "code": ""}
        payload.update(data)
        client.raise_request_exception = True
        with frozen_time():
            return client.post("/packing/sacks-data/side/", payload)

    def test_the_screen_shows_the_ton_state(self):
        client = client_for(self.fx["users"]["dept_head"], language="ar", theme="light")
        client.raise_request_exception = True
        with frozen_time():
            response = client.get(f"/packing/sacks-data/side/?ton={self.bag.number}")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn(self.local_code, body)
        self.assertIn("محلي", body)

    def test_local_to_export_changes_side_and_batch(self):
        response = self._post(side="export", batch=self.export_code)
        self.assertEqual(response.status_code, 302)
        self.group.refresh_from_db()
        self.assertEqual(self.group.side, packing_side.EXPORT)
        self.assertEqual(self.group.packing_batch, "OV W 1126")
        self.assertEqual(packing_side.sacks_side(self.group), packing_side.EXPORT)

    def test_export_to_local_changes_back(self):
        self.group.side = packing_side.EXPORT
        self.group.packing_batch = self.export_code
        self.group.save(update_fields=["side", "packing_batch"])
        response = self._post(side="local", batch=self.local_code)
        import re as _re
        _probs = _re.findall(r"<li>(.*?)</li>", response.content.decode())
        self.assertEqual(response.status_code, 302, _probs)
        self.group.refresh_from_db()
        self.assertEqual(self.group.side, packing_side.LOCAL)
        self.assertEqual(self.group.packing_batch, self.local_code)

    def test_a_batch_from_the_wrong_side_is_refused(self):
        response = self._post(side="export", batch=self.local_code)
        self.assertEqual(response.status_code, 200)
        self.assertIn("مش من باتشات التصدير", response.content.decode())
        self.group.refresh_from_db()
        self.assertEqual(self.group.side, "")

    def test_a_delivered_ton_is_refused(self):
        with frozen_time():
            delivery = Delivery.objects.create(
                report=self.fx["reports"]["now"], destination="STORE",
                customer=self.fx["customer"], created_by=self.fx["users"]["shift_head"],
            )
            DeliveryLine.objects.create(delivery=delivery, sack_group=self.group)
        response = self._post(side="export", batch="OV W 1126")
        self.assertEqual(response.status_code, 200)
        self.assertIn("اتسلّمت", response.content.decode())
        self.group.refresh_from_db()
        self.assertEqual(self.group.side, "")

    def test_a_posted_bypass_with_a_bad_side_is_refused(self):
        response = self._post(side="whatever", batch="OV W 1126")
        self.assertEqual(response.status_code, 200)
        self.assertIn("اختار الجهة الجديدة", response.content.decode())
        self.group.refresh_from_db()
        self.assertEqual(self.group.side, "")
