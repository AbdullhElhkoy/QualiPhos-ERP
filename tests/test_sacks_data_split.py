"""بيانات الشكاير اتقسمت: شاشة محلي وشاشة تصدير، كل واحدة بباتشاتها."""

from django.contrib.messages import get_messages
from django.test import TestCase

from dcp.models import SackGroup
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random

LOCAL_URL = "/packing/sacks-data/local/"
EXPORT_URL = "/packing/sacks-data/export/"


class SacksDataSplitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["dept_head"], language="ar")
        self.client.raise_request_exception = True

    def _post(self, url, payload):
        with frozen_time():
            return self.client.post(url, payload, secure=True, follow=True)

    def _local_group(self):
        return SackGroup.objects.filter(packing_batch="OV W 0127").first()

    def _export_group(self):
        return SackGroup.objects.filter(packing_batch__startswith="OV W 1126").first()

    def test_the_old_route_opens_the_local_screen(self):
        page = self.client.get("/packing/sacks-data/", secure=True)
        self.assertEqual(page.status_code, 302)
        self.assertTrue(page["Location"].endswith(LOCAL_URL))

    def test_each_screen_lists_only_its_own_pallets(self):
        local = self._local_group()
        export = self._export_group()
        self.assertIsNotNone(local)
        self.assertIsNotNone(export)
        local_page = self.client.get(LOCAL_URL, secure=True).content.decode()
        export_page = self.client.get(EXPORT_URL, secure=True).content.decode()
        self.assertNotEqual(local.pk, export.pk)
        self.assertTrue(f'name="row{local.pk}_bag"' in local_page, "الصف المحلي مش في شاشة المحلي")
        self.assertTrue(f'name="row{export.pk}_bag"' not in local_page, "صف التصدير ظهر في شاشة المحلي")
        self.assertTrue(f'name="row{export.pk}_bag"' in export_page, "صف التصدير مش في شاشة التصدير")
        self.assertTrue(f'name="row{local.pk}_bag"' not in export_page, "الصف المحلي ظهر في شاشة التصدير")

    def test_each_screen_offers_only_its_own_batches(self):
        local_page = self.client.get(LOCAL_URL, secure=True).content.decode()
        export_page = self.client.get(EXPORT_URL, secure=True).content.decode()
        self.assertTrue('data-value="OV W 0127"' in local_page, "الباتش المحلي مش في اختيارات المحلي")
        self.assertTrue('data-value="OV W 1126"' not in local_page, "باتش تصدير في اختيارات المحلي")
        self.assertTrue('data-value="OV W 1126"' in export_page, "باتش التصدير مش في اختيارات التصدير")
        self.assertTrue('data-value="OV W 0127"' not in export_page, "باتش محلي في اختيارات التصدير")

    def test_there_is_no_kind_toggle_on_either_screen(self):
        for url in (LOCAL_URL, EXPORT_URL):
            body = self.client.get(url, secure=True).content.decode()
            self.assertNotIn("bk-toggle", body)
            self.assertNotIn('class="bk-opt"', body)
            self.assertNotIn('aria-label="نوع الباتش"', body)

    def test_the_titles_are_the_two_screen_names(self):
        local_page = self.client.get(LOCAL_URL, secure=True).content.decode()
        export_page = self.client.get(EXPORT_URL, secure=True).content.decode()
        self.assertIn('<h1 class="dcp-h1">بيانات شكاير محلي</h1>', local_page)
        self.assertIn('<h1 class="dcp-h1">بيانات شكاير تصدير</h1>', export_page)

    def test_the_local_screen_refuses_an_export_batch(self):
        group = self._local_group()
        before = group.packing_batch
        response = self._post(LOCAL_URL, {"page": "1", f"row{group.pk}_batch": "OV W 1126"})
        said = [str(m) for m in get_messages(response.wsgi_request)]
        group.refresh_from_db()
        self.assertEqual(group.packing_batch, before, said)
        self.assertTrue(any("مش في لستة" in m for m in said), said)
        self.assertIsNone(group.instalment_id)

    def test_the_export_screen_accepts_an_export_batch(self):
        group = self._local_group()
        response = self._post(EXPORT_URL, {"page": "1", f"row{group.pk}_batch": "OV W 1126"})
        body = response.content.decode()
        import re as _re
        said = _re.findall(r"class=\"[^\"]*(?:flash|msg|alert)[^\"]*\"[^>]*>([^<]{3,120})", body)[:4]
        group.refresh_from_db()
        self.assertEqual(group.batch_code, "OV W 1126", (response.status_code, response.redirect_chain, said[:3]))

    def test_the_export_screen_refuses_a_local_batch(self):
        group = self._export_group()
        before = group.batch_code
        self._post(EXPORT_URL, {"page": "1", f"row{group.pk}_batch": "OV W 0127"})
        group.refresh_from_db()
        self.assertEqual(group.batch_code, before)

    def test_the_screen_exports_follow_the_screen(self):
        with frozen_time():
            local = self.client.get("/packing/sacks-data/export.xlsx?kind=local", secure=True)
            export = self.client.get("/packing/sacks-data/export.pdf?kind=export", secure=True)
            everything = self.client.get("/packing/sacks-data/export.xlsx", secure=True)
        self.assertEqual((local.status_code, export.status_code, everything.status_code), (200, 200, 200))
        self.assertLess(len(local.content), len(everything.content))
