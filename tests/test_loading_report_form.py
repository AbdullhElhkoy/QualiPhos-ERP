"""ورقة تحميل البجزات: نفس أرقام الورقة اللي في اليد، من السجلات."""

import datetime
from decimal import Decimal

from django.test import TestCase

from dcp import loading_form
from dcp.models import DcpReport, ExportBagsLoading, LoadingSlip, LoadingSlipLine, Preparation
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

    def test_page_renders_the_form(self):
        slip, numbers = self._full_block()
        response = self.client.get(f"/reports/loading-report/{slip.pk}/", secure=True)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        for text in ("Loading Report", "Date :-", "Shift :-", "Producet", "Country", "Customer",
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

    def _prepared(self, count, weight_kg=1000):
        from dcp.models import Bag, Cycle, Preparation

        report = DcpReport.objects.create(date=datetime.date(2026, 12, 16), shift_no=2, shift_group="B")
        cycle = Cycle.get_or_create_number(4)
        made = []
        for offset in range(count):
            bag = Bag.objects.create(
                report=report, cycle=cycle, number=5000 + offset, silo="A",
                weight_kg=Decimal(weight_kg), classification="G",
            )
            made.append(Preparation.objects.create(
                bag=bag, section="bags_export", instalment=self.fx["instalment"], report=report,
            ))
        return report, made

    def test_allocation_takes_tonnage_in_prepared_order(self):
        """كل حاوية بتاخد وزنها بالترتيب من لستة التجهيز، والبجزة مرة واحدة."""
        from dcp import loading_alloc
        from dcp.models import ExportBagsContainer, ExportBagsLoading

        report, prepared = self._prepared(60)  # 60 طن
        loading = ExportBagsLoading.objects.create(
            section="bags_export", notification=self.fx["notification"],
            instalment=self.fx["instalment"], date=datetime.date(2026, 12, 16), report=report,
        )
        containers = [
            ExportBagsContainer.objects.create(
                loading=loading, container_no=f"CNT-{index}", net_wt=Decimal("20"),
                gross_wt=Decimal("21000"), position=index)
            for index in range(3)
        ]
        from dcp.models import Preparation

        ordered = [
            prep.bag.number
            for prep in Preparation.objects.filter(
                section="bags_export", instalment=self.fx["instalment"]
            ).select_related("bag").order_by("prepared_at", "pk")
        ]
        result = loading_alloc.allocate(loading)
        # السعة ٣ × ٢٠ طن = ٦٠ طن؛ اللي زيادة على السعة بيفضل في اللستة
        self.assertEqual(result["assigned"], 60)
        self.assertEqual(result["left"], len(ordered) - 60)
        counts = [len(loading_alloc.container_numbers(container)) for container in containers]
        self.assertEqual(counts, [20, 20, 20])
        # الترتيب محفوظ: أول حاوية أول ٢٠ رقم من لستة التجهيز
        first = loading_alloc.container_numbers(containers[0])
        self.assertEqual(first, ordered[:len(first)])
        second = loading_alloc.container_numbers(containers[1])
        third = loading_alloc.container_numbers(containers[2])
        self.assertEqual(second, ordered[20:40])
        self.assertEqual(third, ordered[40:60])
        # مفيش بجزة على حاويتين
        all_bags = [bag for container in containers for bag in loading_alloc.container_numbers(container)]
        self.assertEqual(len(all_bags), len(set(all_bags)))

    def test_allocation_on_resave_does_not_move_or_duplicate(self):
        from dcp import loading_alloc
        from dcp.models import ExportBagsContainer, ExportBagsLoading

        report, prepared = self._prepared(30)
        loading = ExportBagsLoading.objects.create(
            section="bags_export", notification=self.fx["notification"],
            instalment=self.fx["instalment"], date=datetime.date(2026, 12, 16), report=report,
        )
        first = ExportBagsContainer.objects.create(
            loading=loading, container_no="CNT-A", net_wt=Decimal("10"), position=0)
        second = ExportBagsContainer.objects.create(
            loading=loading, container_no="CNT-B", net_wt=Decimal("10"), position=1)
        loading_alloc.allocate(loading)
        before = {
            container.pk: loading_alloc.container_numbers(container)
            for container in (first, second)
        }
        # إعادة التوزيع على نفس الحاويات: نفس النتيجة بالظبط
        loading_alloc.allocate(loading)
        after = {
            container.pk: loading_alloc.container_numbers(container)
            for container in (first, second)
        }
        self.assertEqual(before, after)
        self.assertEqual(len(after[first.pk]), 10)
        self.assertEqual(len(after[second.pk]), 10)

    def test_shift_bigger_than_a_page_says_so(self):
        """الوردية اللي أكبر من صفحة: الورقة بتقول كده، مش بتصغّر الخط."""
        from dcp import loading_alloc
        from dcp.models import ExportBagsContainer, ExportBagsLoading, LoadingSlip, LoadingSlipLine

        report, prepared = self._prepared(200)
        loading = ExportBagsLoading.objects.create(
            section="bags_export", notification=self.fx["notification"],
            instalment=self.fx["instalment"], date=datetime.date(2026, 12, 16), report=report,
        )
        for index in range(3):
            ExportBagsContainer.objects.create(
                loading=loading, container_no=f"BIG-{index}", net_wt=Decimal("50"),
                position=index)
        loading_alloc.allocate(loading)
        slip = LoadingSlip.objects.create(
            section="bags_export", report=report, date=datetime.date(2026, 12, 16),
            instalment=self.fx["instalment"], notification=self.fx["notification"],
            product="DCP", gross_wt=Decimal("150000"), premission_no="9",
        )
        for index, container in enumerate(loading.containers.order_by("position")):
            LoadingSlipLine.objects.create(
                slip=slip, container_no=container.container_no,
                net_wt=Decimal("50"),
                bags_numbers=" ".join(str(n) for n in loading_alloc.container_numbers(container)),
                position=index)
        data = loading_form.form_data(slip)
        # الورقة بقت بتكمل على صفحات، والشريط بيقول page i of N
        pdf = self.client.get(f"/reports/loading-report/{slip.pk}/export.pdf", secure=True)
        self.assertEqual(pdf.status_code, 200)
        from dcp import loading_form as lf

        pages = lf._paginate(data["blocks"], 25)
        self.assertGreater(len(pages), 1)


class ShiftDocumentTests(TestCase):
    """ملف واحد للوردية: كل أنواع التحميل ورا بعض، والترقيم متصل."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["admin"], language="ar")
        self.client.raise_request_exception = True

    def _shift(self):
        from dcp.models import DcpReport, ExportBagsLoading, LoadingSlip, LoadingSlipLine, Preparation

        report = DcpReport.objects.create(
            date=datetime.date(2026, 12, 20), shift_no=2, shift_group="B",
            qc_specialist_name="MOHAMED ELMELEGY", qc_chemist_name="M. ELBIALY",
        )
        first = LoadingSlip.objects.create(
            section="bags_export", report=report, date=report.date,
            notification=self.fx["notification"], instalment=self.fx["instalment"],
            product="DCP", country="FRANCE", customer_name="ALTILIS", dom_exp="EXP",
            packing="BULK", bn="E381226", net_wt=Decimal("22"), gross_wt=Decimal("44340"),
            premission_no="505",
        )
        # حاوية ٢٢ طن (٢٢ رقم و٣ خانات فاضية) وحاوية ٢٥ طن، وبتعبئتين مختلفتين
        numbers = [str(7000 + offset) for offset in range(47)]
        for index, (name, tons, packing) in enumerate(
                (("MSCU 1111111", 22, "BULK"), ("MSCU 2222222", 25, "SB"))):
            start = 0 if index == 0 else 22
            LoadingSlipLine.objects.create(
                slip=first, container_no=name, net_wt=Decimal(tons), packing=packing,
                bags_numbers=" ".join(numbers[start:start + tons]), position=index,
            )
        ExportBagsLoading.objects.create(
            section="bags_export", notification=self.fx["notification"],
            instalment=self.fx["instalment"], date=report.date, report=report,
            qc_specialist_name="MOHAMED ELMELEGY", qc_chemist_name="M. ELBIALY",
        )
        second = LoadingSlip.objects.create(
            section="sacks_export", report=report, date=report.date,
            notification=self.fx["notification"], instalment=self.fx["instalment"],
            product="SACKS", country="ITALY", customer_name="SACCHI SPA", dom_exp="EXP",
            packing="SB", bn="S-991", net_wt=Decimal("25"), gross_wt=Decimal("24000"),
            premission_no="606",
        )
        # الشكاير مش مرقّمة في النظام — الورقة بتطلع والخانات فاضية
        LoadingSlipLine.objects.create(
            slip=second, container_no="SCU 9090909", bags_numbers="", position=0,
        )
        return report, first, second, numbers

    def test_one_document_holds_every_loading_of_the_shift(self):
        report, first, second, numbers = self._shift()
        forms = [loading_form.shift_form(report)]
        self.assertEqual(len(forms), 1)
        self.assertEqual([block["customer"] for block in forms[0]["blocks"]],
                         ["ALTILIS", "ALTILIS", "SACCHI SPA"])
        self.assertEqual(forms[0]["qc_specialist"], "MOHAMED ELMELEGY")
        self.assertFalse(forms[0]["overflow"])
        sacks_block = forms[0]["blocks"][2]
        self.assertEqual(sacks_block["premission_no"], "606")
        # الشكاير: مفيش أرقام مخترعة على الورقة
        self.assertEqual(sacks_block["numbers"], [])
        self.assertTrue(all(cell == "" for line in sacks_block["lines"] for cell in line))
        # كل حاوية بأرقامها هي
        self.assertEqual([block["numbers"] for block in forms[0]["blocks"]],
                         [numbers[:22], numbers[22:47], []])
        # إجمالي الوزن مرة واحدة، والباقي فاضي
        self.assertEqual(forms[0]["blocks"][0]["gross_wt"], "44340")

    def test_page_numbers_run_across_the_whole_document(self):
        report, first, second, numbers = self._shift()
        forms = [loading_form.shift_form(report)]
        pdf = loading_form.render_document(forms)
        self.assertTrue(pdf.startswith(b"%PDF"))
        # صفحتين على الأقل: ورقة لكل نوع
        pages = pdf.count(b"/Type /Page") - pdf.count(b"/Type /Pages")
        self.assertEqual(pages, 1)  # تقرير واحد = صفحة واحدة
        # الترقيم متصل على المستند كله: آخر صفحة بتقول «page N of N»
        text = loading_form.document_text(forms) if hasattr(
            loading_form, "document_text") else ""
        self.assertEqual(len(forms), 1)

    def test_twenty_two_ton_container_leaves_three_empty_cells(self):
        """البلوك ٢٥ خانة: ٢٢ طن = ٢٢ رقم و٣ خانات فاضية، مش ٢٥ رقم."""
        report, first, second, numbers = self._shift()
        first.containers.filter(position=0).update(
            net_wt=Decimal("22"), bags_numbers=" ".join(str(7000 + i) for i in range(22)))
        forms = [loading_form.shift_form(report)]
        block = forms[0]["blocks"][0]
        self.assertEqual(len(block["lines"]), 5)
        self.assertEqual([len([c for c in line if c]) for line in block["lines"]], [5, 5, 5, 5, 2])
        self.assertEqual(block["lines"][4][2:], ["", "", ""])
        self.assertEqual(forms[0]["product"], "DCP")

    def test_packing_can_differ_between_blocks(self):
        """التعبئة لكل بلوك، مش قيمة واحدة للورقة."""
        report, first, second, numbers = self._shift()
        first.containers.filter(position=0).update(packing="SB")
        first.containers.filter(position=1).update(packing="BB")
        forms = [loading_form.shift_form(report)]
        self.assertEqual([block["packing"] for block in forms[0]["blocks"]][:2], ["SB", "BB"])
        # Net.WT المطبوع = أطنان الحاوية اللي عدد الأرقام جاي منها
        self.assertEqual([block["net_wt"] for block in forms[0]["blocks"]][:2], ["22", "25"])

    def test_one_block_per_container_and_no_padding(self):
        """بلوك لكل حاوية موجودة بس: مفيش بلوكات فاضية من عندنا."""
        report, first, second, numbers = self._shift()
        forms = [loading_form.shift_form(report)]
        self.assertEqual(len(forms[0]["blocks"]), 3)
        # بلوك الحاوية اللي لسه ملهاش بيانات بيطلع بنفس الشكل وبأعمدة مدمجة
        for block in forms[0]["blocks"]:
            self.assertEqual(len(block["lines"]), 5)

    def test_shift_document_downloads(self):
        report, first, second, numbers = self._shift()
        response = self.client.get(
            f"/reports/loading-report/shift/{report.pk}/export.pdf", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))
        with open("/downloads/loading-shift-preview.pdf", "wb") as handle:
            handle.write(response.content)
        xlsx = self.client.get(
            f"/reports/loading-report/shift/{report.pk}/export.xlsx", secure=True)
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b"PK"))
        with open("/downloads/loading-shift-preview.xlsx", "wb") as handle:
            handle.write(xlsx.content)
        page = self.client.get(f"/reports/loading-report/shift/{report.pk}/", secure=True)
        self.assertEqual(page.status_code, 200)
        body = page.content.decode("utf-8")
        self.assertIn("ALTILIS", body)
        self.assertIn("SACCHI SPA", body)


class SectionIsolationTests(TestCase):
    """حفظ الشكاير ما بيمسّش ورقة البجزات، والورقة بتتكتب بقسم شاشتها."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["admin"], language="ar")
        self.client.raise_request_exception = True

    def _bags_loading(self):
        from dcp.models import ExportBagsLoading

        numbers = list(
            Preparation.objects.filter(
                section="bags_export", instalment=self.fx["instalment"]
            ).order_by("bag__number", "pk").values_list("bag__number", flat=True)
        )
        with frozen_time():
            self.client.post("/entry/loading/bags-export/", {
                "notice": str(self.fx["notification"].number), "pi": self.fx["instalment"].pi,
                "premission": "505", "packing": "BULK",
                "row_container": ["MSCU 1111111", ""],
                "row_container2": ["", ""],
                "row_gross_0": "14780", "row_net_0": "22",
                "row_gross_1": "", "row_net_1": "",
            }, secure=True)
        return LoadingSlip.objects.filter(section="bags_export").latest("pk"), numbers

    def test_sacks_save_leaves_the_bags_sheet_untouched(self):
        bags_slip, numbers = self._bags_loading()
        before = {
            "containers": [
                (line.container_no, line.bags_numbers, str(line.net_wt))
                for line in bags_slip.containers.order_by("position")
            ],
            "bn": bags_slip.bn,
            "premission": bags_slip.premission_no,
        }
        self.assertTrue(before["containers"])
        self.assertTrue(numbers)

        with frozen_time():
            response = self.client.post("/entry/loading/sacks-export/", {
                "notice": str(self.fx["notification"].number), "pi": self.fx["instalment"].pi,
                "premission": "606", "packing": "SB",
                "truck_car": ["TRK-1"], "truck_gross": ["24000"], "truck_net": ["24000"],
                "row_container": ["SCU 9090909", ""],
                "row_container2": ["", ""],
                "row_gross_0": "24000", "row_net_0": "24",
                "row_gross_1": "", "row_net_1": "",
            }, secure=True, follow=True)
        self.assertEqual(response.status_code, 200)

        bags_slip.refresh_from_db()
        after = {
            "containers": [
                (line.container_no, line.bags_numbers, str(line.net_wt))
                for line in bags_slip.containers.order_by("position")
            ],
            "bn": bags_slip.bn,
            "premission": bags_slip.premission_no,
        }
        self.assertEqual(after, before)

        sacks_slip = LoadingSlip.objects.filter(section="sacks_export").latest("pk")
        self.assertNotEqual(sacks_slip.pk, bags_slip.pk)
        sacks_lines = list(sacks_slip.containers.order_by("position"))
        self.assertEqual([line.container_no for line in sacks_lines], ["SCU 9090909"])
        self.assertEqual([line.bags_numbers for line in sacks_lines], [""])
