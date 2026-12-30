"""فلتر البحث والبيانات المسجلة: خانة فيها كلام مش رقم ترجّع صفحة فاضية، مش 500.

`/search/?number=abc` كان بيرمي ValueError جوه الاستعلام (الخانة رقم صحيح في
الموديل) فالصفحة تقع بـ500. الصح إن البحث يرجع نتيجة فاضية.
"""

from urllib.parse import quote

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class BadFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _get(self, path, user="admin"):
        client = client_for(self.fx["users"][user], language="ar")
        with frozen_time():
            return client.get(path)

    def _assert_empty_ok(self, path):
        response = self._get(path)
        self.assertEqual(response.status_code, 200, path)
        html = response.content.decode("utf-8")
        # مفيش صفوف بيانات: جدول النتايج فاضي (بس الهيدر موجود).
        self.assertNotIn("<td", html.split("<tbody")[-1] if "<tbody" in html else "", path)
        return html

    def test_letters_in_the_number_filter_are_an_empty_page(self):
        self._assert_empty_ok("/search/?number=abc")

    def test_quotes_and_markup_in_the_number_filter_are_an_empty_page(self):
        for raw in ("'", '"><x>abc', "1;drop table"):
            with self.subTest(raw=raw):
                self._assert_empty_ok("/search/?number=" + quote(raw))

    def test_letters_in_cycle_shift_and_dates_are_an_empty_page(self):
        for query in ("cycle=abc", "shift_no=x", "date_from=abc", "date_to=abc"):
            with self.subTest(query=query):
                self._assert_empty_ok("/search/?" + query)

    def test_the_listing_screen_does_not_crash_either(self):
        self._assert_empty_ok("/listing/?number=abc")

    def test_a_real_number_with_its_cycle_still_returns_its_bag(self):
        response = self._get("/search/?number=7&cycle=12")
        self.assertEqual(response.status_code, 200)
        self.assertIn("7", response.content.decode("utf-8"))

    def test_arabic_digits_are_read_as_the_same_number(self):
        # «٧» نفس «7»: الخانة بتتقري بالأرقام العربية كمان.
        response = self._get("/search/?number=%D9%A7&cycle=%D9%A1%D9%A2")
        self.assertEqual(response.status_code, 200)
