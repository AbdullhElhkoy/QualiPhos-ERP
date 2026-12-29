"""مصنع حمض الفسفوريك (PA): الشل الفاضي — الصفحة، الكارت في الرئيسية، والدخول."""

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class PaShellTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self, who="admin"):
        return client_for(self.fx["users"][who], language="ar")

    def test_the_plant_page_opens(self):
        r = self._client().get("/pa/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "حمض الفسفوريك")
        self.assertContains(r, "PA")

    def test_the_page_is_empty_of_sections(self):
        """الشل: مفيش أي قسم أو رابط لشاشة لسه ما اتبنتش."""
        r = self._client().get("/pa/")
        self.assertContains(r, "مفيش أقسام في المصنع ده لحد الآن")
        self.assertNotContains(r, "/entry/")
        self.assertNotContains(r, "/records/")
        self.assertNotContains(r, "/stock/")

    def test_the_chooser_shows_the_pa_card(self):
        r = self._client().get("/")
        self.assertContains(r, 'href="/pa/"')
        self.assertContains(r, "حمض الفسفوريك")

    def test_any_signed_in_user_can_open_it(self):
        r = self._client("specialist").get("/pa/")
        self.assertEqual(r.status_code, 200)

    def test_anonymous_is_sent_to_login(self):
        r = self.client.get("/pa/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])
