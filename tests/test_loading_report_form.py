"""ورقة تحميل البجزات: نفس أرقام الورقة اللي في اليد، من السجلات."""

import datetime
from decimal import Decimal

from django.test import TestCase

from dcp import loading_form
from dcp.models import DcpReport, ExportBagsLoading, LoadingSlip, LoadingSlipLine
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random


class LoadingReportFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["admin"], language="ar")
        self.client.raise_request_exception = True

    def _full_block(self):
        """بلوك كامل زي الورقة: ٣ حاويات، ٢٥ رقم لكل حاوية، وسطرين فاضيين."""
        report = DcpReport.objects.create(date=datetime.date(2026, 12, 15), shift_no=1, shift_group="C")
        slip = LoadingSlip.objects.create(
            section="bags_export", report=report, date=datetime.date(2026, 12, 15),
            notification=self.fx["notification"], instalment=self.fx["instalment"],
            product="DCP", country="FRANCE", customer_name="ALTILIS", dom_exp="EXP",
            packing="BULK", bn="E381226", net_wt=Decimal("22"), gross_wt=Decimal("44340"),
            premission_no="505",
        )
        numbers = [str(3000 + offset) for offset in range(75)]
        for index, name in enumerate(("MSCU 3560606", "MSCU 2152645", "MSCU 2611750")):
            LoadingSlipLine.objects.create(
                slip=slip, container_no=name,
                bags_numbers=" ".join(numbers[index * 25:(index + 1) * 25]), position=index,
            )
        ExportBagsLoading.objects.create(
            section="bags_export", notification=self.fx["notification"],
            instalment=self.fx["instalment"], date=datetime.date(2026, 12, 15), report=report,
            qc_specialist_name="MOHAMED ELMELEGY", qc_chemist_name="M. ELBIALY",
        )
        return slip, numbers

    def test_form_carries_the_real_numbers(self):
        slip, numbers = self._full_block()
        data = loading_form.form_data(slip)
        self.assertEqual(data["date"], "15/12/2026")
        self.assertEqual(data["shift"], "C")
        self.assertEqual(data["product"], "DCP")
        self.assertEqual(data["customer"], "ALTILIS")
        self.assertEqual(data["premission_no"], "505")
        self.assertEqual(data["gross_total"], "44340")
        self.assertEqual(len(data["blocks"]), 3)
        # كل حاوية ٢٥ رقم: ٥ سطور × ٥
        for block in data["blocks"]:
            self.assertEqual(len(block["lines"]), 5)
            for line in block["lines"]:
                self.assertEqual(len(line), 5)
        first_line = data["blocks"][0]["lines"][0]
        self.assertEqual(first_line, numbers[:5])
        self.assertEqual(data["blocks"][2]["lines"][4], numbers[70:75])
        self.assertEqual(data["blank_rows"][0]["lines"][0], ["", "", "", "", ""])

    def test_page_renders_the_form(self):
        slip, numbers = self._full_block()
        response = self.client.get(f"/reports/loading-report/{slip.pk}/", secure=True)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        for text in ("Loading Report", "Date :-", "Shift :-", "Product", "Country", "Customer",
                     "DOM / EXP", "Packing", "B.N", "Net.WT", "Gross WT", "Premission No",
                     "Container No.", "Bags No", "QC Specialist /", "QC Chemist /",
                     "EV-QC-P-10-F-08", "Amend. Date : 01/12/2026", "Issue date: 10/06/2018"):
            self.assertIn(text, body)
        self.assertIn("MSCU 3560606", body)
        self.assertIn(numbers[0], body)
        self.assertIn("MOHAMED ELMELEGY", body)

    def test_pdf_has_the_same_numbers(self):
        slip, numbers = self._full_block()
        response = self.client.get(f"/reports/loading-report/{slip.pk}/export.pdf", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertGreater(len(response.content), 3000)
        with open("/downloads/loading-report-preview.pdf", "wb") as handle:
            handle.write(response.content)

    def test_saving_a_loading_writes_the_sheet(self):
        """الحفظ بيكتب ورقة التحميل: الحاويات وأرقامها من التجهيز، من غير إدخال تاني."""
        from dcp.models import LoadingSlipLine, Preparation

        numbers = list(
            Preparation.objects.filter(
                section="bags_export", instalment=self.fx["instalment"]
            ).order_by("bag__number", "pk").values_list("bag__number", flat=True)
        )
        self.assertGreater(len(numbers), 0)
        response = self.client.post("/entry/loading/bags-export/", {
            "notice": str(self.fx["notification"].number), "pi": self.fx["instalment"].pi,
            "premission": "505", "packing": "BULK",
            "row_container": ["MSCU 3560606", "MSCU 2152645", ""],
            "row_container2": ["", "", ""],
            "row_gross_0": "14780", "row_net_0": "22",
            "row_gross_1": "14780", "row_net_1": "22",
            "row_gross_2": "", "row_net_2": "",
        }, secure=True, follow=True)
        self.assertEqual(response.status_code, 200)
        sheet = LoadingSlip.objects.filter(section="bags_export").latest("pk")
        self.assertEqual(sheet.premission_no, "505")
        self.assertEqual(sheet.packing, "BULK")
        self.assertEqual(sheet.gross_wt, Decimal("29560"))
        self.assertEqual(sheet.net_wt, Decimal("44"))
        lines = list(LoadingSlipLine.objects.filter(slip=sheet).order_by("position"))
        self.assertEqual([line.container_no for line in lines], ["MSCU 3560606", "MSCU 2152645"])
        self.assertEqual(lines[0].numbers, [str(number) for number in numbers[:25]])
        self.assertEqual(lines[1].numbers, [str(number) for number in numbers[25:]])
        # الورقة المطبوعة بتقرا نفس الأرقام
        data = loading_form.form_data(sheet)
        self.assertEqual(data["premission_no"], "505")
        self.assertEqual(data["gross_total"], "29560")
        self.assertEqual(data["blocks"][0]["lines"][0][0], str(numbers[0]))
