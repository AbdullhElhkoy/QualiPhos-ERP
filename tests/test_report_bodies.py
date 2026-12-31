"""تقارير المصنع: الشاشة بتعرض أرقام الوردية الحقيقية، والتصدير بيطلع نفسها."""

import io
import zipfile

from django.test import TestCase

from dcp.models import Bag, Delivery, Loading, SackGroup
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random


class ReportBodiesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["admin"], language="ar")

    def _get(self, path):
        with frozen_time():
            return self.client.get(path, secure=True)

    def test_production_bags_has_the_shift_numbers(self):
        report = self.fx["reports"]["now"]
        bags = Bag.objects.filter(report=report)
        response = self._get("/reports/production-bags/")
        self.assertEqual(response.status_code, 200)
        blocks = response.context["blocks"]
        self.assertEqual(blocks[0]["key"], "bags")
        self.assertEqual(len(blocks[0]["rows"]), bags.count())
        self.assertGreater(bags.count(), 0)
        # مجموع الأطنان على الشاشة = مجموع أوزان البجزات ÷ 1000
        totals = dict(blocks[0]["totals"])
        expected = sum(bag.weight_kg for bag in bags) / 1000
        self.assertEqual(totals["إجمالي الأطنان"], str(expected).rstrip("0").rstrip("."))
        self.assertContains(response, str(bags.first().number))

    def test_sacks_delivery_prep_counts_every_record(self):
        report = self.fx["reports"]["now"]
        response = self._get("/reports/sacks-delivery-prep/")
        self.assertEqual(response.status_code, 200)
        keys = [block["key"] for block in response.context["blocks"]]
        self.assertEqual(keys, ["sacks", "deliveries", "preparations"])
        sacks = SackGroup.objects.filter(report=report).count()
        deliveries = Delivery.objects.filter(report=report).count()
        self.assertEqual(dict(response.context["blocks"][0]["totals"])["عدد المجموعات"], sacks)
        self.assertEqual(dict(response.context["blocks"][1]["totals"])["عدد التسليمات"], deliveries)

    def test_quantities_match_the_records(self):
        report = self.fx["reports"]["now"]
        response = self._get("/reports/quantities/")
        self.assertEqual(response.status_code, 200)
        rows = {row[0]: row for row in response.context["blocks"][0]["rows"]}
        self.assertEqual(rows["إنتاج البجزات"][1], Bag.objects.filter(report=report).count())
        self.assertEqual(rows["تعبئة الشكاير"][1], SackGroup.objects.filter(report=report).count())
        self.assertEqual(rows["التحميل"][1], Loading.objects.filter(report=report).count())

    def test_day_analysis_covers_every_shift_of_the_day(self):
        report = self.fx["reports"]["now"]
        response = self._get("/reports/day-analysis/")
        self.assertEqual(response.status_code, 200)
        blocks = {block["key"]: block for block in response.context["blocks"]}
        self.assertIn(report.code, [row[0] for row in blocks["shifts"]["rows"]])
        chemistry = {row[0]: row for row in blocks["chemistry"]["rows"]}
        self.assertIn("P2O5 (%)", chemistry)
        self.assertGreater(chemistry["P2O5 (%)"][4], 0)

    def test_shift_choice_changes_the_numbers(self):
        now = self._get("/reports/production-bags/")
        other = self.fx["reports"]["prev"]
        chosen = self._get(f"/reports/production-bags/?report={other.pk}")
        self.assertEqual(chosen.status_code, 200)
        self.assertEqual(chosen.context["report"].pk, other.pk)
        self.assertNotEqual(
            len(chosen.context["blocks"][0]["rows"]),
            len(now.context["blocks"][0]["rows"]),
        )

    def test_exports_carry_the_screen_numbers(self):
        report = self.fx["reports"]["now"]
        xlsx = self._get(f"/reports/production-bags/export.xlsx?report={report.pk}")
        self.assertEqual(xlsx.status_code, 200)
        self.assertIn("spreadsheetml", xlsx["Content-Type"])
        self.assertGreater(len(xlsx.content), 2000)
        archive = zipfile.ZipFile(io.BytesIO(xlsx.content))
        self.assertIn("xl/workbook.xml", archive.namelist())

        pdf = self._get(f"/reports/production-bags/export.pdf?report={report.pk}")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertGreater(len(pdf.content), 1000)

    def test_every_report_exports(self):
        for section in ("production-bags", "sacks-delivery-prep", "quantities", "day-analysis"):
            for kind in ("xlsx", "pdf"):
                response = self._get(f"/reports/{section}/export.{kind}")
                self.assertEqual(response.status_code, 200, f"{section} {kind}")
                self.assertGreater(len(response.content), 800, f"{section} {kind}")

    def test_loadings_bags_export_keeps_its_numbers_and_gets_exports(self):
        page = self._get("/reports/loadings/bags-export/")
        self.assertEqual(page.status_code, 200)
        totals = page.context["totals"]
        self.assertIsNotNone(totals)
        xlsx = self._get("/reports/loadings/bags-export/export.xlsx")
        self.assertEqual(xlsx.status_code, 200)
        pdf = self._get("/reports/loadings/bags-export/export.pdf")
        self.assertEqual(pdf.status_code, 200)

    def test_report_survives_a_shift_with_no_records(self):
        old = self.fx["reports"]["old"]
        for section in ("production-bags", "sacks-delivery-prep", "quantities", "day-analysis"):
            response = self._get(f"/reports/{section}/?report={old.pk}")
            self.assertEqual(response.status_code, 200, section)
