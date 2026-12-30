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

    def test_the_home_shows_seven_section_cards(self):
        """الرئيسية بقت سبع كروت مربعة — التبويبات القديمة اتشالت."""
        r = self._client().get("/pa/")
        for href, name in (
            ("/pa/trucks/", "عربيات"),
            ("/pa/cubes/", "مكعبات"),
            ("/pa/jerrycans/", "جراكن"),
            ("/pa/floor/", "الأرضية"),
            ("/pa/loading/", "التحميل"),
            ("/pa/unloaded/", "عربيات لم يتم تحميلها"),
            ("/pa/receive/", "استلام البجزات"),
        ):
            self.assertContains(r, f'href="{href}"')
            self.assertContains(r, name)
        # الكروت القديمة راحت
        self.assertNotContains(r, "استلام بجزات من DCP")
        self.assertNotContains(r, "فاضي لحد ما يتفتح")

    def test_the_three_packing_sections_offer_the_two_concentrations(self):
        """كل قسم تعبئة بيفتح على التركيزين، والتركيز بيفتح على جدول الإدخال."""
        for path, name, grade in (
            ("/pa/trucks/", "تحميل عربيات", "61.5"),
            ("/pa/jerrycans/", "تعبئة جراكن", "43"),
            ("/pa/cubes/", "تعبئة مكعبات", "61.5"),
        ):
            r = self._client().get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertContains(r, name)
            self.assertContains(r, "61.5%")
            self.assertContains(r, "43%")
            self.assertContains(r, f"?grade={grade}")
            # مربعات التركيز بس — الجدول بيظهر بعد اختيار التركيز
            self.assertNotContains(r, "<table")
            grid = self._client().get(f"{path}?grade={grade}")
            self.assertEqual(grid.status_code, 200)
            self.assertContains(grid, "<table")

    def test_the_receiving_section_reads_dcp_without_concentration_tiles(self):
        """استلام البجزات بيقرا حركات DCP — من غير مربعات تركيز."""
        r = self._client().get("/pa/receive-dcp/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "استلام البجزات")
        self.assertNotContains(r, "61.5%")
        self.assertNotContains(r, "43%")

    def test_an_unknown_section_is_a_404(self):
        self.assertEqual(self._client().get("/pa/unknown/").status_code, 404)
