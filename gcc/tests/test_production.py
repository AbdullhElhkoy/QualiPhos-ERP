"""GCC production entry: bags, C numbers per plant, duplicate guard."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from gcc import models


class ProductionEntryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-op", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.plant, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        self.other, _ = models.Plant.objects.update_or_create(
            code="GCC2", defaults={"name_ar": "كلوريد الكالسيوم المحبب 2", "is_active": True})

    def _open_shift(self, code="GCC1"):
        return self.client.post(reverse("gcc:shift", args=[code]))

    def test_open_shift_then_save_bags(self):
        self._open_shift()
        response = self.client.post(reverse("gcc:production", args=["GCC1"]), {
            "sample_code": "S-1",
            "sample_silo": "A",
            "mc": "1.5",
            "row_number": ["101", "102"],
            "row_weight": ["1000", "1000"],
            "row_batch": ["B-1", "B-1"],
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        token = models.set_current_plant(self.plant)
        try:
            self.assertEqual(models.Bag.objects.count(), 2)
            self.assertEqual(models.SampleGroup.objects.count(), 1)
            self.assertEqual(models.Sequence.load(models.Sequence.KIND_C_NUMBER).current, 1)
        finally:
            models.reset_current_plant(token)

    def test_duplicate_bag_number_in_same_plant_is_refused(self):
        self._open_shift()
        payload = {"row_number": ["201"], "row_weight": ["1000"], "row_batch": [""]}
        self.client.post(reverse("gcc:production", args=["GCC1"]), payload, follow=True)
        response = self.client.post(reverse("gcc:production", args=["GCC1"]), payload, follow=True)
        self.assertContains(response, "مسجل قبل كده")
        token = models.set_current_plant(self.plant)
        try:
            self.assertEqual(models.Bag.objects.count(), 1)
        finally:
            models.reset_current_plant(token)

    def test_same_number_allowed_in_the_other_plant(self):
        self._open_shift("GCC1")
        self._open_shift("GCC2")
        payload = {"row_number": ["301"], "row_weight": ["1000"], "row_batch": [""]}
        self.client.post(reverse("gcc:production", args=["GCC1"]), payload, follow=True)
        self.client.post(reverse("gcc:production", args=["GCC2"]), payload, follow=True)
        self.assertEqual(models.Bag.objects.all_plants().count(), 2)
