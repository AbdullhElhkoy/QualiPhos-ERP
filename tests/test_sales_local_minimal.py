"""إخطار العميل المحلي بيتسجل بالاسم بس.

الشاشة المحلية بقى فيها خانة «اسم العميل» وبس: الرقم بيتحدد لوحده، والتاريخ
تاريخ اليوم، ومفيش أصناف ولا دفعات. إخطار التصدير زي ما هو — لسه بيطلب رقم
وتاريخ وصنف ودفعة.
"""

import re

from django.test import TestCase
from django.utils import timezone

from dcp.models import SalesNotification
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random


class LocalNoticeMinimalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()
        self.local_notice = SalesNotification.objects.get(kind="local", number=1)

    def _client(self):
        return client_for(self.fx["users"]["notice_user"], language="ar")

    def test_new_local_notice_saves_with_the_name_only(self):
        response = self._client().post("/sales/local/new/", {"customer_name": "شركة النيل"}, follow=True)
        self.assertEqual(response.status_code, 200)
        notice = SalesNotification.objects.filter(kind="local").order_by("-number").first()
        self.assertEqual(notice.customer_name, "شركة النيل")
        self.assertEqual(notice.number, 2)
        self.assertEqual(notice.date, timezone.localdate())
        # الصنف ثابت على إخطار DCP المحلي: سطر واحد بالمنتج، من غير كمية.
        self.assertEqual(notice.items.count(), 1)
        self.assertEqual(notice.items.first().name, "ثنائي فوسفات الكالسيوم")
        self.assertEqual(notice.instalments.count(), 0)

    def test_every_new_local_notice_takes_the_next_number(self):
        client = self._client()
        client.post("/sales/local/new/", {"customer_name": "أول عميل"}, follow=True)
        client.post("/sales/local/new/", {"customer_name": "تاني عميل"}, follow=True)
        numbers = list(
            SalesNotification.objects.filter(kind="local").order_by("number").values_list("number", flat=True)
        )
        self.assertEqual(numbers, [1, 2, 3])

    def _form_fields(self, url):
        """أسماء الحقول جوه فورم الإخطار نفسه — مش الهيدر ولا القوالب المخفية."""
        html = self._client().get(url).content.decode()
        start = html.index('<form id="notice-form"')
        form = html[start:html.index("</form>", start)]
        return set(re.findall(r'name="([^"]+)"', form))

    def test_local_form_has_one_field_and_no_items_or_instalments(self):
        self.assertEqual(
            self._form_fields("/sales/local/new/"),
            {"csrfmiddlewaretoken", "customer_name", "item_name"},
        )

    def test_export_form_is_untouched(self):
        fields = self._form_fields("/sales/export/new/")
        for field in ("number", "date", "item_code", "item_qty", "inst_pi", "inst_qty", "notes"):
            self.assertIn(field, fields)

    def test_export_still_needs_an_item_and_an_instalment(self):
        before = SalesNotification.objects.filter(kind="export").count()
        self._client().post(
            "/sales/export/new/",
            {"number": "9", "date": "2026-12-25", "customer_name": "شركة أكمي"},
            follow=True,
        )
        self.assertEqual(SalesNotification.objects.filter(kind="export").count(), before)

    def test_editing_a_local_notice_keeps_its_number_date_and_items(self):
        before = SalesNotification.objects.get(pk=self.local_notice.pk)
        number, date, items = before.number, before.date, before.items.count()
        self._client().post(f"/sales/{before.pk}/edit/", {"customer_name": "اسم معدّل"}, follow=True)
        after = SalesNotification.objects.get(pk=self.local_notice.pk)
        self.assertEqual(after.customer_name, "اسم معدّل")
        self.assertEqual(after.number, number)
        self.assertEqual(after.date, date)
        self.assertEqual(after.items.count(), items)

    def test_deleting_a_local_notice_removes_it(self):
        pk = self.local_notice.pk
        self._client().post(f"/sales/local/{pk}/delete/", follow=True)
        self.assertFalse(SalesNotification.objects.filter(pk=pk).exists())

    def test_get_does_not_delete(self):
        pk = self.local_notice.pk
        self._client().get(f"/sales/local/{pk}/delete/")
        self.assertTrue(SalesNotification.objects.filter(pk=pk).exists())

    def test_delete_needs_the_notice_permission(self):
        pk = self.local_notice.pk
        client_for(self.fx["users"]["chemist"], language="ar").post(f"/sales/local/{pk}/delete/", follow=True)
        self.assertTrue(SalesNotification.objects.filter(pk=pk).exists())
