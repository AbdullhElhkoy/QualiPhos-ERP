"""قفل البجزة: القفل بيتاخد قبل فحص «متحمّل قبل كده»، والفحص والكتابة في نفس الـtransaction."""

from decimal import Decimal
from unittest import mock

from django.test import TestCase

from dcp.models import (
    Bag, Customer, Delivery, DeliveryLine, LoadingLine, LocalLoadingRow, Preparation, SackGroup,
)
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random


class BagLockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        reset_sequences()

    def _client(self):
        client = client_for(self.fx["users"]["shift_head"])
        client.raise_request_exception = True
        return client

    def _post(self, url, data):
        with frozen_time():
            return self._client().post(url, data, follow=True)

    def _floor_group(self, pallet_no=78):
        """مجموعة شكاير على بالة دخلت المخزن بتسليم، وبجزتها مش متجهزة."""
        prepared = set(Preparation.objects.values_list("bag_id", flat=True))
        bag = Bag.objects.exclude(pk__in=prepared).first()
        group = SackGroup.objects.create(
            source_bag=bag, sacks_count=20, weight_per_sack_kg=Decimal("25.00"),
            packing_batch="OV W 0998", pallet_no=pallet_no, classification="G",
            created_by=self.fx["users"]["shift_head"],
        )
        delivery = Delivery.objects.create(
            destination="STORE", created_by=self.fx["users"]["shift_head"],
        )
        DeliveryLine.objects.create(delivery=delivery, sack_group=group)
        return group

    # --- الترتيب: القفل قبل الفحص -------------------------------------------------

    def test_the_lock_comes_before_the_eligibility_check_in_bags_local(self):
        bag = Bag.objects.get(number=2)
        calls = []

        def lock(ids):
            calls.append(("lock", list(ids)))

        def eligible():
            calls.append(("check", None))
            return Bag.objects.filter(pk=bag.pk)

        with mock.patch("dcp.views.loading_views._lock_delivery_tons", side_effect=lock), \
                mock.patch("dcp.views.loading_views._loading_eligible_bags", side_effect=eligible):
            self._post("/entry/loading/bags-local/", {
                "customer": "1", "numbers": "2", "row_kind": ["بالتات"],
                "row_gross": ["10500"], "row_net": ["10000"],
            })
        self.assertEqual([kind for kind, _ in calls[:2]], ["lock", "check"])
        self.assertEqual(calls[0][1], [bag.pk])

    def test_the_lock_comes_before_the_eligibility_check_in_bulk(self):
        bag = Bag.objects.get(number=2)
        calls = []

        def lock(ids):
            calls.append(("lock", list(ids)))

        def eligible():
            calls.append(("check", None))
            return Bag.objects.filter(pk=bag.pk)

        with mock.patch("dcp.views.loading_views._lock_delivery_tons", side_effect=lock), \
                mock.patch("dcp.views.loading_views._loading_eligible_bags", side_effect=eligible):
            self._post("/entry/loading/bulk/", {
                "notice": "1", "pi": "G115", "numbers": "2", "row_gross": ["21000"],
            })
        self.assertEqual([kind for kind, _ in calls[:2]], ["lock", "check"])
        self.assertEqual(calls[0][1], [bag.pk])

    def test_the_floor_pallet_lock_covers_its_source_bag(self):
        group = self._floor_group()
        calls = []
        with mock.patch(
            "dcp.views.loading_views._lock_delivery_tons",
            side_effect=lambda ids: calls.append(list(ids)),
        ):
            self._post("/entry/loading/sacks-local/", {
                "customer": "1", "floor_pick": [str(group.pallet_no)],
            })
        self.assertTrue(calls)
        self.assertIn(group.source_bag_id, calls[0])

    def test_preparation_locks_the_ton_before_its_checks(self):
        bag = Bag.objects.get(number=2)
        calls = []
        with mock.patch(
            "dcp.views.preparation_views._lock_delivery_tons",
            side_effect=lambda ids: calls.append(list(ids)),
        ):
            self._post("/entry/preparation/bags_export/", {
                "notice": "1", "pi": "G115", "row_ton": ["2"], "row_code": ["12"],
            })
        self.assertTrue(calls)
        self.assertIn(bag.pk, calls[0])

    # --- نفس الطن ما يتحمّلش مرتين ------------------------------------------------

    def test_a_ton_cannot_be_loaded_twice_in_bags_local(self):
        payload = {
            "customer": "1", "numbers": "2", "row_kind": ["بالتات"],
            "row_gross": ["10500"], "row_net": ["10000"],
        }
        self._post("/entry/loading/bags-local/", payload)
        lines = LoadingLine.objects.filter(bag__number=2).count()
        response = self._post("/entry/loading/bags-local/", payload)
        self.assertEqual(LoadingLine.objects.filter(bag__number=2).count(), lines)
        self.assertIn("مش متاحة للتحميل", response.content.decode())

    def test_a_ton_cannot_be_loaded_twice_in_bulk(self):
        payload = {"notice": "1", "pi": "G115", "numbers": "2", "row_gross": ["21000"]}
        self._post("/entry/loading/bulk/", payload)
        lines = LoadingLine.objects.filter(bag__number=2).count()
        response = self._post("/entry/loading/bulk/", payload)
        self.assertEqual(LoadingLine.objects.filter(bag__number=2).count(), lines)
        self.assertIn("مش متاحة للتحميل", response.content.decode())

    def test_a_ton_cannot_be_prepared_twice(self):
        payload = {
            "notice": "1", "pi": "G115", "row_ton": ["2"], "row_code": ["12"],
        }
        self._post("/entry/preparation/bags_export/", payload)
        count = Preparation.objects.filter(bag__number=2).count()
        response = self._post("/entry/preparation/bags_export/", payload)
        self.assertEqual(Preparation.objects.filter(bag__number=2).count(), count)
        self.assertIn("متجهّز قبل كده", response.content.decode())

    def test_a_floor_pallet_cannot_be_loaded_twice(self):
        group = self._floor_group()
        payload = {"customer": "1", "floor_pick": [str(group.pallet_no)]}
        self._post("/entry/loading/sacks-local/", payload)
        rows = LocalLoadingRow.objects.filter(numbers=str(group.pallet_no)).count()
        response = self._post("/entry/loading/sacks-local/", payload)
        self.assertEqual(LocalLoadingRow.objects.filter(numbers=str(group.pallet_no)).count(), rows)
        self.assertIn("ما اتحفظش", response.content.decode())
