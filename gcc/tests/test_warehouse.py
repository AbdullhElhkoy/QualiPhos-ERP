"""GCC warehouse: delivery, packing, preparation, and the loading rule."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from gcc import models


class WarehouseTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-wh", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.plant, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        self.other, _ = models.Plant.objects.update_or_create(
            code="GCC2", defaults={"name_ar": "كلوريد الكالسيوم المحبب 2", "is_active": True})
        self.client.post(reverse("gcc:shift", args=["GCC1"]))
        self.client.post(reverse("gcc:production", args=["GCC1"]), {
            "row_number": ["501"], "row_weight": ["1000"], "row_batch": [""]})

    def url(self, name):
        return reverse(f"gcc:{name}", args=["GCC1"])

    def test_loading_refuses_a_bag_that_never_entered_the_store(self):
        response = self.client.post(self.url("loading"), {"bags": "501"}, follow=True)
        self.assertContains(response, "مش متسلّمة للمخزن")
        self.assertEqual(models.LoadingLine.objects.all_plants().count(), 0)

    def test_loading_refuses_a_delivered_but_unprepared_bag(self):
        self.client.post(self.url("delivery"), {"bags": "501"}, follow=True)
        response = self.client.post(self.url("loading"), {"bags": "501"}, follow=True)
        self.assertContains(response, "مش متجهّزة")
        self.assertEqual(models.LoadingLine.objects.all_plants().count(), 0)

    def test_full_cycle_delivers_prepares_and_loads(self):
        self.client.post(self.url("delivery"), {"bags": "501"}, follow=True)
        self.client.post(self.url("preparation"), {"bag": "501", "section": "bags_export"}, follow=True)
        response = self.client.post(self.url("loading"), {"bags": "501", "customer": "ACME"}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(models.LoadingLine.objects.all_plants().count(), 1)
        self.assertEqual(models.Preparation.objects.all_plants().count(), 1)

    def test_packing_needs_a_store_delivery(self):
        response = self.client.post(self.url("packing"), {"bag": "501", "sacks": "40"}, follow=True)
        self.assertContains(response, "متسلّم للمخزن الأول")
        self.client.post(self.url("delivery"), {"bags": "501"}, follow=True)
        self.client.post(self.url("packing"), {"bag": "501", "sacks": "40", "batch": "B-9"}, follow=True)
        self.assertEqual(models.SackGroup.objects.all_plants().count(), 1)

    def test_loading_line_without_delivery_shows_as_data_error(self):
        token = models.set_current_plant(self.plant)
        try:
            report = models.ShiftReport.objects.get()
            bag = models.Bag.objects.get(number=501)
            loading = models.Loading.objects.create(report=report, customer_name="X")
            models.LoadingLine.objects.create(loading=loading, bag=bag)
        finally:
            models.reset_current_plant(token)
        response = self.client.get(self.url("loading"))
        self.assertContains(response, "خطأ بيانات")

    def test_other_plant_bags_are_invisible(self):
        report_date = models.ShiftReport.objects.all_plants().first().date
        token = models.set_current_plant(self.other)
        try:
            report = models.ShiftReport.objects.create(
                date=report_date, shift_no=1, shift_group="A", created_by=self.user)
            models.Bag.objects.create(report=report, number=999, weight_kg=1000)
        finally:
            models.reset_current_plant(token)
        response = self.client.post(self.url("delivery"), {"bags": "999"}, follow=True)
        self.assertContains(response, "مش موجودة في المصنع ده")
