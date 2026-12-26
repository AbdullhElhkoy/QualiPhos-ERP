"""GCC isolation: a plant can never see another plant's rows."""

from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from gcc import models


class PlantIsolationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-admin", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.one, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        self.two, _ = models.Plant.objects.update_or_create(
            code="GCC2", defaults={"name_ar": "كلوريد الكالسيوم المحبب 2", "is_active": True})

    def _report(self, plant, number):
        token = models.set_current_plant(plant)
        try:
            report, _created = models.ShiftReport.objects.get_or_create(
                date=date(2026, 12, 26), shift_no=1, shift_group="A",
                defaults={"created_by": self.user},
            )
            models.Bag.objects.create(report=report, number=number, weight_kg=1000)
            return report
        finally:
            models.reset_current_plant(token)

    def test_query_without_plant_fails(self):
        with self.assertRaises(models.PlantNotSet):
            list(models.Bag.objects.all())

    def test_each_plant_sees_only_its_bags(self):
        self._report(self.one, 1)
        self._report(self.two, 2)

        token = models.set_current_plant(self.one)
        try:
            self.assertEqual([bag.number for bag in models.Bag.objects.all()], [1])
        finally:
            models.reset_current_plant(token)

        token = models.set_current_plant(self.two)
        try:
            self.assertEqual([bag.number for bag in models.Bag.objects.all()], [2])
        finally:
            models.reset_current_plant(token)

    def test_same_shift_and_bag_number_in_both_plants(self):
        self._report(self.one, 7)
        self._report(self.two, 7)
        self.assertEqual(models.Bag.objects.all_plants().count(), 2)
        self.assertEqual(models.ShiftReport.objects.all_plants().count(), 2)

    def test_inactive_plant_is_404(self):
        self.two.is_active = False
        self.two.save()
        response = self.client.get(reverse("gcc:home", args=["GCC2"]))
        self.assertEqual(response.status_code, 404)

    def test_home_page_counts_only_this_plant(self):
        self._report(self.one, 11)
        self._report(self.two, 22)
        self._report(self.two, 23)
        response = self.client.get(reverse("gcc:home", args=["GCC1"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["bags_count"], 1)
        self.assertEqual(len(response.context["reports"]), 1)

    def test_choose_shows_every_plant_but_links_only_active_ones(self):
        self.two.is_active = False
        self.two.save()
        response = self.client.get(reverse("gcc:choose") + "?ask=1")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "كلوريد الكالسيوم المحبب 1")
        self.assertContains(response, "كلوريد الكالسيوم المحبب 2")          # ظاهر في القايمة
        self.assertContains(response, 'aria-disabled="true"')  # بس مش لينك
        self.assertNotContains(response, reverse("gcc:home", args=["GCC2"]))
        self.assertContains(response, reverse("gcc:home", args=["GCC1"]))

    def test_choose_lists_dcp_as_an_option(self):
        response = self.client.get(reverse("gcc:choose") + "?ask=1")
        self.assertContains(response, reverse("dcp:home"))


class UsersPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-viewer", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)

    def test_users_page_lists_users_without_a_plant(self):
        response = self.client.get(reverse("gcc:users"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "gcc-viewer")

    def test_users_page_needs_login(self):
        self.client.logout()
        response = self.client.get(reverse("gcc:users"))
        self.assertEqual(response.status_code, 302)
