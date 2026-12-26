"""GCC returns and reports: the balance moves with the records, never a counter."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from gcc import models


class ReturnsAndReportsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-rep", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.plant, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        self.client.post(reverse("gcc:shift", args=["GCC1"]))
        self.client.post(reverse("gcc:production", args=["GCC1"]), {
            "row_number": ["701", "702"], "row_weight": ["1000", "1000"], "row_batch": ["", ""]})

    def url(self, name):
        return reverse(f"gcc:{name}", args=["GCC1"])

    def test_warehouse_return_removes_the_delivery_line(self):
        self.client.post(self.url("delivery"), {"bags": "701"}, follow=True)
        self.assertEqual(models.DeliveryLine.objects.all_plants().count(), 1)
        response = self.client.post(self.url("returns_store"), {"bag": "701"}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(models.DeliveryLine.objects.all_plants().count(), 0)
        self.assertEqual(models.Delivery.objects.all_plants().count(), 0)
        self.assertEqual(models.WarehouseReturn.objects.all_plants().count(), 1)

    def test_loaded_bag_cannot_be_returned(self):
        self.client.post(self.url("delivery"), {"bags": "701"}, follow=True)
        self.client.post(self.url("preparation"), {"bag": "701"}, follow=True)
        self.client.post(self.url("loading"), {"bags": "701"}, follow=True)
        response = self.client.post(self.url("returns_store"), {"bag": "701"}, follow=True)
        self.assertContains(response, "ما ينفعش يترجع")
        self.assertEqual(models.WarehouseReturn.objects.all_plants().count(), 0)

    def test_customer_return_is_recorded_per_plant(self):
        self.client.post(self.url("returns_customer"), {"customer": "ACME", "tons": "12.5"}, follow=True)
        self.assertEqual(models.CustomerReturn.objects.all_plants().count(), 1)

    def test_reports_page_and_export(self):
        self.client.post(self.url("delivery"), {"bags": "701"}, follow=True)
        page = self.client.get(self.url("reports"))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(len(page.context["rows"]), 1)
        export = self.client.get(self.url("reports_xlsx"))
        self.assertEqual(export.status_code, 200)
        self.assertIn("spreadsheetml", export["Content-Type"])
        self.assertGreater(len(export.content), 1000)
        pdf = self.client.get(self.url("reports_pdf"))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_reports_do_not_mix_plants(self):
        other, _ = models.Plant.objects.update_or_create(
            code="GCC2", defaults={"name_ar": "كلوريد الكالسيوم المحبب 2", "is_active": True})
        self.client.post(reverse("gcc:shift", args=["GCC2"]))
        self.client.post(reverse("gcc:production", args=["GCC2"]), {
            "row_number": ["801"], "row_weight": ["1000"], "row_batch": [""]})
        page = self.client.get(self.url("reports"))
        self.assertEqual(len(page.context["rows"]), 1)
        self.assertEqual(page.context["rows"][0]["bags"], 2)
