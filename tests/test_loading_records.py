"""البيانات المسجلة في التحميل: عربية في كل سطر، وحاويات تحت عربياتها.

المحلي: القائمة = عربية واحدة، والسطر في البيانات المسجلة بيوري رقمها وأرقامها ووزنها.
التصدير: الإخطار والـ PI، والعربيات بأوزانها، وأرقام الحاويات تحت كل عربية.
"""

from decimal import Decimal

from django.test import TestCase

from dcp.models import (
    ExportBagsContainer,
    ExportBagsLoading,
    ExportTruck,
    LocalLoading,
    SalesInstalment,
    SalesNotification,
)
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class LoadingRecordsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self, user="shift_head"):
        return client_for(self.fx["users"][user], language="ar")

    def _post(self, path, data, user="shift_head"):
        client = self._client(user)
        with frozen_time():
            return client.post(path, data, follow=True)

    def test_export_loading_saves_trucks_and_puts_containers_under_them(self):
        self._post("/entry/loading/bags-export/", {
            "notice": "1", "pi": "G115", "qc_chemist": "5",
            "truck_car": ["ABC-1", "DEF-2", ""],
            "truck_gross": ["30000", "31000", ""],
            "truck_net": ["28000", "29000", ""],
            "row_truck": ["0", "1", ""],
            "row_container": ["CONT-1", "CONT-2", ""],
            "row_container2": ["", "", ""],
            "row_gross_0": "21000", "row_net_0": "20000",
            "row_gross_1": "22000", "row_net_1": "21000",
            "row_gross_2": "", "row_net_2": "",
        })
        slip = ExportBagsLoading.objects.filter(section="bags_export").latest("pk")
        trucks = list(slip.trucks.order_by("position"))
        self.assertEqual([truck.car_number for truck in trucks], ["ABC-1", "DEF-2"])
        self.assertEqual(trucks[0].gross_wt, Decimal("30000"))
        self.assertEqual(trucks[1].net_wt, Decimal("29000"))
        containers = list(slip.containers.order_by("position"))
        self.assertEqual(len(containers), 2)
        self.assertEqual(containers[0].truck_id, trucks[0].pk)
        self.assertEqual(containers[1].truck_id, trucks[1].pk)

    def test_export_records_show_truck_numbers_weights_and_containers(self):
        slip = ExportBagsLoading.objects.create(
            section="bags_export",
            notification=SalesNotification.objects.filter(kind="export").first(),
            instalment=SalesInstalment.objects.first(),
        )
        truck = ExportTruck.objects.create(
            loading=slip, car_number="XYZ-77", gross_wt=Decimal("31000"),
            net_wt=Decimal("29000"), position=0,
        )
        ExportBagsContainer.objects.create(
            loading=slip, truck=truck, container_no="MSKU-1", container_no_2="MSKU-2",
            gross_wt=Decimal("21000"), net_wt=Decimal("20000"), position=0,
        )
        with frozen_time():
            html = self._client().get("/records/loading/bags-export/").content.decode("utf-8")
        self.assertIn("XYZ-77", html)
        self.assertIn("MSKU-1", html)
        self.assertIn("MSKU-2", html)
        self.assertIn("أرقام الحاويات", html)
        self.assertIn("أوزان العربيات", html)

    def test_local_bagzat_numbers_are_written_on_the_loading_row(self):
        self._post("/entry/loading/bags-local/", {
            "customer": "1", "car_number": "TRK-5", "numbers": "2",
            "row_kind": ["بالتات"], "row_gross": ["10500"], "row_net": ["10000"],
        })
        loading = LocalLoading.objects.filter(section="bags_local").latest("pk")
        self.assertEqual(loading.car_number, "TRK-5")
        self.assertTrue(loading.numbers.strip(), "أرقام البجزات المحمّلة لازم تتكتب على القائمة")
        self.assertIn("2", loading.numbers)

    def test_local_records_show_the_truck_its_numbers_and_its_weight(self):
        loading = LocalLoading.objects.create(
            section="sacks_local", car_number="TRK-9", customer_name="عميل",
            numbers="12، 13",
        )
        loading.rows.create(loading_type="فرش", net_wt=Decimal("5"), gross_wt=Decimal("0"), position=0)
        with frozen_time():
            html = self._client().get("/records/loading/sacks-local/").content.decode("utf-8")
        self.assertIn("TRK-9", html)
        self.assertIn("12", html)
        self.assertIn("العربية", html)
        self.assertIn("Net WT", html)

    def test_every_loading_section_renders_a_table_or_a_clear_empty_note(self):
        client = self._client()
        for section in ("bags-export", "sacks-export", "bulk-export", "bags-local",
                        "bags-industrial", "sacks-local"):
            with self.subTest(section=section):
                with frozen_time():
                    response = client.get(f"/records/loading/{section}/")
                self.assertEqual(response.status_code, 200)
                html = response.content.decode("utf-8")
                self.assertTrue(
                    "<table" in html or "لسه بيتحدد" in html or "مفيش تحميل" in html,
                    section,
                )

    def test_loading_sections_export_to_excel_and_pdf(self):
        client = self._client()
        for section in ("bags-export", "bags-local", "bulk-export"):
            for kind in ("xlsx", "pdf"):
                with self.subTest(section=section, kind=kind):
                    with frozen_time():
                        response = client.get(f"/records/loading/{section}/export.{kind}")
                    self.assertEqual(response.status_code, 200)
