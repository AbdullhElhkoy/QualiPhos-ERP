"""البوابة: تسجيل واحد لكل مصنع، والرئيسية بتتبني منه."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from gcc import models
from portal import plants


class ChooserTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="portal-user", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        for code, name_ar, name_en in (
            ("GCC1", "كلوريد الكالسيوم المحبب 1", "Granular Calcium Chloride 1"),
            ("GCC2", "كلوريد الكالسيوم المحبب 2", "Granular Calcium Chloride 2"),
        ):
            models.Plant.objects.update_or_create(
                code=code, defaults={"name_ar": name_ar, "name_en": name_en, "is_active": True})

    def test_root_is_the_chooser(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("portal:dcp_home"))
        self.assertContains(response, reverse("gcc:home", args=["GCC1"]))
        self.assertContains(response, reverse("gcc:home", args=["GCC2"]))
        self.assertContains(response, reverse("accounts:users"))

    def test_dcp_home_lives_behind_its_card(self):
        response = self.client.get(reverse("portal:dcp_home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "مرحباً بك في مصنع ثنائي فوسفات الكالسيوم")

    def test_inactive_plant_has_no_card_and_no_screen(self):
        models.Plant.objects.filter(code="GCC2").update(is_active=False)
        response = self.client.get("/")
        self.assertNotContains(response, reverse("gcc:home", args=["GCC2"]))
        self.assertEqual(self.client.get(reverse("gcc:home", args=["GCC2"])).status_code, 404)

    def test_adding_a_plant_row_adds_a_card_and_a_url(self):
        """مصنع جديد = سطر واحد في جدول المصانع."""
        models.Plant.objects.create(
            code="GCC3", name_ar="كلوريد الكالسيوم المحبب 3",
            name_en="Granular Calcium Chloride 3", is_active=True)
        response = self.client.get("/")
        self.assertContains(response, reverse("gcc:home", args=["GCC3"]))
        home = self.client.get(reverse("gcc:home", args=["GCC3"]))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, "كلوريد الكالسيوم المحبب 3")

    def test_registration_carries_the_english_name(self):
        self.client.cookies["django_language"] = "en"
        response = self.client.get("/")
        self.assertContains(response, "Granular Calcium Chloride 1")
        self.assertContains(response, "Di-calcium phosphate")

    def test_plant_roles_gate_the_card_and_the_screen(self):
        models.Plant.objects.filter(code="GCC2").update(allowed_roles="manager")
        chemist = User.objects.create_user(
            username="portal-chemist", password="Passw0rd!2026", role=User.ROLE_CHEMIST)
        self.client.force_login(chemist)
        response = self.client.get("/")
        self.assertNotContains(response, reverse("gcc:home", args=["GCC2"]))
        self.assertEqual(self.client.get(reverse("gcc:home", args=["GCC2"])).status_code, 404)

    def test_registration_list_matches_the_rows(self):
        codes = [entry.code for entry in plants.entries(self.user)]
        self.assertEqual(codes, ["DCP", "PA", "GCC1", "GCC2"])
        self.assertEqual(plants.get("gcc1").prefix, "/gcc/GCC1/")
        self.assertEqual(plants.get("pa").prefix, "/pa/")

    def test_users_card_is_admin_only(self):
        chemist = User.objects.create_user(
            username="portal-viewer", password="Passw0rd!2026", role=User.ROLE_CHEMIST)
        self.client.force_login(chemist)
        response = self.client.get("/")
        self.assertNotContains(response, reverse("accounts:users"))
        self.assertContains(response, reverse("portal:dcp_home"))

    def test_card_heading_is_the_plant_code(self):
        response = self.client.get("/")
        body = response.content.decode()
        for code in ("DCP", "GCC1", "GCC2"):
            self.assertIn(f"<b>{code}</b>", body)
        self.assertIn('class="card" href="/dcp/"', body)
        self.assertIn('class="card" href="/users/"', body)

    def test_date_is_rendered_server_side(self):
        response = self.client.get("/")
        self.assertContains(response, '<span class="date">')
        self.assertNotContains(response, "toLocaleDateString")

    def test_the_app_top_bar_is_on_top(self):
        """شريط التطبيق زي ما هو: بحث، شات، تنبيهات، تبديل الثيم، اللغة، المستخدم."""
        response = self.client.get("/")
        body = response.content.decode()
        for marker in ('class="dcp-top"', 'class="dcp-search"', 'dcp-theme',
                       "setlang", 'class="dcp-nav"', 'dcp-user__name'):
            self.assertIn(marker, body)

    def test_theme_comes_from_the_app_setting(self):
        response = self.client.get("/")
        self.assertContains(response, 'data-theme="light"')
        self.user.theme = "dark"
        self.user.save()
        response = self.client.get("/")
        self.assertContains(response, 'data-theme="dark"')
