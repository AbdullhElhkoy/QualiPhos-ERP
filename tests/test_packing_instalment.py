"""باتش التعبئة إجباري، والبالة التصدير مربوطة بدفعتها (ومنه الـPI)."""

import datetime
from decimal import Decimal

from django.test import TestCase

from dcp.models import (Bag, Cycle, DcpReport, SackGroup, SalesInstalment,
                        SalesNotification)
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random


class PackingBatchLinkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["dept_head"], language="ar")
        self.client.raise_request_exception = True

    def _bag(self, number):
        from dcp.models import Batch  # noqa: F401  (الموديل موجود، مش مستخدم هنا)

        report, _made = DcpReport.objects.get_or_create(
            date=datetime.date(2026, 12, 24), shift_no=1, shift_group="A",
        )
        cycle = Cycle.get_or_create_number(9)
        bag = Bag.objects.create(report=report, cycle=cycle, number=number, silo="A",
                                 weight_kg=Decimal("1000"), classification="G")
        return bag

    def _group(self, bag, code="DCP 11126"):
        return SackGroup.objects.create(source_bag=bag, sacks_count=40, packing_batch=code,
                                        pallet_no=1, classification="G")

    def _post(self, bag, batch="", instalment=None, group=None, index=None, url=None, extra=None):
        index = index if index is not None else (group.pk if group is not None else 1)
        payload = {"page": "1", f"row{index}_bag": str(bag.number), f"row{index}_batch": batch}
        if instalment is not None:
            payload[f"row{index}_instalment"] = str(instalment.pk)
        if extra:
            payload.update(extra)
        with frozen_time():
            return self.client.post(url or "/packing/sacks-data/local/", payload, secure=True)

    def test_a_pallet_cannot_be_saved_without_a_batch(self):
        bag = self._bag(9101)
        group = self._group(bag)
        self._post(bag, batch="", group=group)
        group.refresh_from_db()
        self.assertEqual(group.packing_batch, "DCP 11126")
        self.assertIsNone(group.instalment_id)

    def test_a_pallet_cannot_be_saved_without_a_batch_even_with_an_empty_list(self):
        """لستة الباتشات فاضية كانت بتخلي الحفظ يعدّي — ما بقاش."""
        bag = self._bag(9102)
        from dcp.models import PackingBatch

        group = self._group(bag)
        PackingBatch.objects.all().delete()
        SalesNotification.objects.filter(kind="export").update(batch_no="")
        SalesInstalment.objects.all().update(batch_no="")
        self._post(bag, batch="", group=group)
        group.refresh_from_db()
        self.assertEqual(group.packing_batch, "DCP 11126")

    def test_an_export_pallet_resolves_to_its_instalment_and_pi(self):
        notification = SalesNotification.objects.create(
            kind="export", number=778, customer_name="ALTILIS", country="FRANCE", pi="PI-778",
            date=datetime.date(2026, 12, 24),
        )
        instalment = SalesInstalment.objects.create(
            notification=notification, pi="PI-778", batch_no="EXP-778", quantity=Decimal("50"),
        )
        bag = self._bag(9103)
        group = self._group(bag)
        self._post(bag, batch="EXP-778", instalment=instalment, group=group,
                   url="/packing/sacks-data/export/")
        group.refresh_from_db()
        self.assertEqual(group.instalment_id, instalment.pk)
        self.assertEqual(group.batch_code, "EXP-778")
        self.assertEqual(group.pi, "PI-778")
        # الكود مش متخزن مرتين كنص
        self.assertEqual(group.packing_batch, "")

    def test_a_local_pallet_saves_with_no_instalment(self):
        bag = self._bag(9104)
        local = self.fx["packing_batch"] if "packing_batch" in self.fx else None
        code = local.code if local is not None else None
        if not code:
            from dcp.models import PackingBatch

            code = PackingBatch.objects.first().code
        group = self._group(bag)
        self._post(bag, batch=code, group=group)
        group.refresh_from_db()
        self.assertIsNone(group.instalment_id)
        self.assertEqual(group.packing_batch, code)
        self.assertEqual(group.batch_code, code)
        self.assertEqual(group.pi, "")

    def _export_instalment(self, number, batch, pi):
        notification = SalesNotification.objects.create(
            kind="export", number=number, customer_name="ALTILIS", country="FRANCE", pi=pi,
            date=datetime.date(2026, 12, 24),
        )
        return SalesInstalment.objects.create(
            notification=notification, pi=pi, batch_no=batch, quantity=Decimal("50"),
        )

    def test_a_new_export_pallet_is_numbered_inside_its_instalment(self):
        instalment = self._export_instalment(779, "EXP-779", "PI-779")
        first = self._bag(9106)
        second = self._bag(9107)
        report = first.report
        extra = {"report": str(report.pk)}
        self._post(first, batch="EXP-779", instalment=instalment, index=900,
                   url="/entry/sacks/", extra=extra)
        self._post(second, batch="EXP-779", instalment=instalment, index=901,
                   url="/entry/sacks/", extra=extra)
        made = list(SackGroup.objects.filter(instalment=instalment).order_by("pallet_no"))
        self.assertEqual([g.pallet_no for g in made], [1, 2])
        self.assertEqual({g.packing_batch for g in made}, {""})
        self.assertEqual({g.batch_code for g in made}, {"EXP-779"})
        self.assertEqual({g.pi for g in made}, {"PI-779"})

    def test_the_packing_screen_does_not_show_the_pi(self):
        instalment = self._export_instalment(780, "EXP-780", "PI-780-SECRET")
        bag = self._bag(9108)
        group = self._group(bag)
        self._post(bag, batch="EXP-780", instalment=instalment, group=group,
                   url="/packing/sacks-data/export/")
        group.refresh_from_db()
        self.assertEqual(group.instalment_id, instalment.pk)
        with frozen_time():
            page = self.client.get("/packing/sacks-data/export/", secure=True)
        self.assertEqual(page.status_code, 200)
        body = page.content.decode()
        self.assertNotIn("PI-780-SECRET", body)
        self.assertNotIn("PI", body.split("EXP-780")[0][-400:])
        self.assertIn("EXP-780", body)

    def test_a_batch_code_shared_by_two_instalments_links_neither(self):
        """كود باتش على دفعتين: البالّة بتتحفظ بالكود النصي، مش مربوطة بدفعة غلط."""
        one = self._export_instalment(781, "EXP-781", "PI-781-A")
        self._export_instalment(782, "EXP-781", "PI-781-B")
        bag = self._bag(9109)
        group = self._group(bag)
        self._post(bag, batch="EXP-781", group=group, url="/packing/sacks-data/export/")
        group.refresh_from_db()
        self.assertIsNone(group.instalment_id)
        self.assertEqual(group.batch_code, "EXP-781")
        self.assertEqual(group.pi, "")
        self.assertNotEqual(group.instalment_id, one.pk)

    def test_a_legacy_pallet_reads_exactly_as_before(self):
        """البالات القديمة: نص باتش ومن غير دفعة — تقرا زي ما هي."""
        bag = self._bag(9105)
        group = SackGroup.objects.create(source_bag=bag, sacks_count=40, packing_batch="DCP 11126",
                                         pallet_no=1, classification="G")
        self.assertIsNone(group.instalment_id)
        self.assertEqual(group.batch_code, "DCP 11126")
        self.assertEqual(group.pi, "")
