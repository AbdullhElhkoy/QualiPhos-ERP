"""قفل نوع التعبئة: طن متعبّى محلي ما يتجهّزش تصدير، والعكس."""

from decimal import Decimal

from django.test import TestCase

from dcp.models import Preparation, SackGroup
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
