"""The English UI must render: the compiled catalog has to be readable.

Regression test for the corrupt ``locale/en/LC_MESSAGES/django.mo``: gettext
could not read its header, fell back to ASCII, and every page raised
UnicodeDecodeError (HTTP 500) whenever the language cookie said ``en``.
"""

from django.test import TestCase
from django.utils import translation

from accounts.models import User
from accounts.permissions import grant_defaults


class EnglishLocaleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="en_check", password="Passw0rd!2026", role=User.ROLE_MANAGER
        )
        grant_defaults(self.user)

    def test_catalog_is_readable_and_translates(self):
        with translation.override("en"):
            self.assertEqual(translation.gettext("دخول"), "Sign in")
            self.assertEqual(translation.gettext("الرئيسية"), "Home")

    def test_login_page_renders_in_english(self):
        self.client.cookies["django_language"] = "en"
        response = self.client.get("/login/", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Sign in", response.content.decode("utf-8"))

    def test_signed_in_pages_render_in_english(self):
        self.client.force_login(self.user)
        self.client.cookies["django_language"] = "en"
        for path in ("/", "/entry/", "/reports/", "/spec/", "/records/", "/sales/"):
            response = self.client.get(path, secure=True)
            self.assertEqual(response.status_code, 200, path)
            self.assertEqual(response["Content-Type"].split(";")[0], "text/html", path)
