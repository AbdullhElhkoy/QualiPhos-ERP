"""صفحة استخراج التقارير: أربعة أعمدة، صف لكل وردية، والوردية لينك للمعاينة."""

from django.test import TestCase

from dcp.models import DcpReport
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random


class ReportsIndexTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["admin"], language="ar")
        self.client.raise_request_exception = True

    def _get(self, path):
        with frozen_time():
            return self.client.get(path, secure=True)

    def test_every_report_has_the_four_column_index(self):
        for section in ("production-bags", "sacks-delivery-prep", "quantities", "day-analysis"):
            response = self._get(f"/reports/{section}/")
            self.assertEqual(response.status_code, 200, section)
            body = response.content.decode("utf-8")
            for label in ("اليوم", "الوردية", "QC SPECIALIST", "QC Chemist"):
                self.assertIn(label, body, f"{section}: {label}")
            rows = response.context["rows"]
            self.assertEqual(len(rows), DcpReport.objects.count(), section)

    def test_shift_name_links_to_the_preview(self):
        report = self.fx["reports"]["now"]
        response = self._get("/reports/production-bags/")
        self.assertContains(response, f"/reports/production-bags/{report.pk}/")

    def test_preview_without_a_design_says_so_and_offers_no_download(self):
        report = self.fx["reports"]["now"]
        response = self._get(f"/reports/quantities/{report.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "لسه ما وصلش")
        self.assertNotContains(response, "export.pdf")
        self.assertNotContains(response, "export.xlsx")

    def test_loading_index_lists_shifts_with_qc_names_and_links(self):
        response = self._get("/reports/loadings/bags-export/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        for label in ("اليوم", "الوردية", "QC SPECIALIST", "QC Chemist"):
            self.assertIn(label, body)
        rows = response.context["rows"]
        self.assertTrue(rows)
        self.assertContains(response, f"/reports/loading-report/shift/{rows[0]['pk']}/")

    def test_loading_preview_has_preview_and_both_downloads(self):
        slip_id = self.fx["delivery"].pk  # موجود بس مش مضمون — بنجيب ورقة تحميل حقيقية
        from dcp.models import LoadingSlip

        slip = LoadingSlip.objects.first()
        response = self._get(f"/reports/loading-report/{slip.pk}/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        self.assertIn("Loading Report", body)
        self.assertIn(f"/reports/loading-report/{slip.pk}/export.xlsx", body)
        self.assertIn(f"/reports/loading-report/{slip.pk}/export.pdf", body)
        # صفحة عرض بس: الورقة نفسها مفيهاش أي إدخال
        sheet = body.split('class="lf-sheet"', 1)[1]
        self.assertNotIn("<input", sheet)
        self.assertNotIn("<select", sheet)
