"""قسم مش موجود في تصدير البيانات المسجلة: 404، مش 500.

`_records_export` بترمي `Http404` من غير ما تستوردها في `records_views`، فالاسم
كان بيطلع NameError ويرجّع 500 بدل 404.
"""

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class RecordsExportNotFoundTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_unknown_section_export_is_404(self):
        client = client_for(self.fx["users"]["admin"])
        for suffix in ("xlsx", "pdf"):
            with self.subTest(suffix=suffix):
                response = client.get(f"/records/no-such-section/export.{suffix}")
                self.assertEqual(response.status_code, 404)
