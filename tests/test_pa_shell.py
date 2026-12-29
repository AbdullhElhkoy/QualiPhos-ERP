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

    def test_the_page_links_to_nothing_outside_the_plant(self):
        """الشل: مفيش أي رابط لشاشة DCP أو GCC لسه ما اتبنتش."""
        r = self._client().get("/pa/")
        self.assertNotContains(r, "/entry/")
        self.assertNotContains(r, "/records/")
        self.assertNotContains(r, "/stock/")
        self.assertNotContains(r, "/gcc/")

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


class PaSectionsTests(TestCase):
    """أقسام المصنع: أربعة كروت، وكل قسم فيه مربعين 61.5% و43% فاضيين."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["admin"], language="ar")

    def test_the_home_shows_the_four_section_cards(self):
        r = self._client().get("/pa/")
        for href, name in (
            ("/pa/receive-dcp/", "استلام بجزات من DCP"),
            ("/pa/trucks/", "تحميل عربيات"),
            ("/pa/jerrycans/", "تعبئة جراكن"),
            ("/pa/cubes/", "تعبئة مكعبات"),
        ):
            self.assertContains(r, f'href="{href}"')
            self.assertContains(r, name)

    def test_the_three_packing_sections_have_the_two_empty_tiles(self):
        for path, name in (
            ("/pa/trucks/", "تحميل عربيات"),
            ("/pa/jerrycans/", "تعبئة جراكن"),
            ("/pa/cubes/", "تعبئة مكعبات"),
        ):
            r = self._client().get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertContains(r, name)
            self.assertContains(r, "61.5%")
            self.assertContains(r, "43%")
            self.assertContains(r, "مفيش بيانات لسه")
            # فاضي: مفيش جدول ولا خانة إدخال جوه القسم
            self.assertNotContains(r, "<table")
            self.assertNotContains(r, 'name="save"')

    def test_the_receiving_section_stays_empty(self):
        """قسم استلام البجزات فاضي بالكامل: مفيش مربعات تركيز جواه."""
        r = self._client().get("/pa/receive-dcp/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "استلام بجزات من DCP")
        self.assertContains(r, "مفيش حاجة في القسم ده لحد الآن")
        self.assertNotContains(r, "61.5%")
        self.assertNotContains(r, "43%")
        self.assertNotContains(r, "<table")

    def test_an_unknown_section_is_a_404(self):
        self.assertEqual(self._client().get("/pa/unknown/").status_code, 404)
