from django.test import TestCase
from django.urls import reverse

from dcp.models import AnalysisItem
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class AnalysisItemsPage(TestCase):
    """صفحة عناصر التحليل: إضافة عنصر، ومنع الأكواد الغلط، وإيقاف بدل المسح."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["manager"], language="ar")

    def _add(self, client, **fields):
        data = {"kind": "CHEM", "code": "MG", "label": "ماغنسيوم", "unit": "%", "position": "1"}
        data.update(fields)
        return client.post(reverse("dcp:analysis_items"), data, follow=True)

    def test_the_page_opens(self):
        r = self._client().get(reverse("dcp:analysis_items"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "عناصر التحليل")

    def test_a_new_item_is_added(self):
        client = self._client()
        self._add(client, code="mg")
        item = AnalysisItem.objects.get(code="MG")
        self.assertEqual(item.kind, AnalysisItem.CHEM)
        self.assertEqual(item.label, "ماغنسيوم")
        self.assertTrue(item.is_active)

    def test_a_reserved_code_is_refused(self):
        client = self._client()
        r = self._add(client, code="MC")
        self.assertFalse(AnalysisItem.objects.filter(code="MC").exists())
        self.assertContains(r, "ما اتضافش")

    def test_a_duplicate_code_is_refused(self):
        client = self._client()
        self._add(client, code="MG")
        r = self._add(client, code="MG", label="تاني")
        self.assertEqual(AnalysisItem.objects.filter(code="MG").count(), 1)
        self.assertContains(r, "مستخدم")

    def test_a_code_with_arabic_or_symbols_is_refused(self):
        client = self._client()
        r = self._add(client, code="مغ")
        self.assertFalse(AnalysisItem.objects.filter(label="ماغنسيوم").exists())
        self.assertContains(r, "حروف إنجليزي")

    def test_a_missing_label_is_refused(self):
        client = self._client()
        r = self._add(client, code="MG", label="  ")
        self.assertFalse(AnalysisItem.objects.filter(code="MG").exists())
        self.assertContains(r, "ما اتضافش")

    def test_stopping_an_item_keeps_it(self):
        client = self._client()
        self._add(client, code="MG")
        item = AnalysisItem.objects.get(code="MG")
        client.post(reverse("dcp:analysis_items"),
                    {"action": "toggle", "item": item.pk}, follow=True)
        item.refresh_from_db()
        self.assertFalse(item.is_active)
        self.assertTrue(AnalysisItem.objects.filter(pk=item.pk).exists())
        client.post(reverse("dcp:analysis_items"),
                    {"action": "toggle", "item": item.pk}, follow=True)
        item.refresh_from_db()
        self.assertTrue(item.is_active)

    def test_a_reader_cannot_add(self):
        reader = client_for(self.fx["users"]["specialist"], language="ar")
        reader.post(reverse("dcp:analysis_items"),
                    {"kind": "CHEM", "code": "MG", "label": "ماغنسيوم"}, follow=True)
        self.assertFalse(AnalysisItem.objects.filter(code="MG").exists())
