"""مصنع حمض الفسفوريك (PA): شاشات الأقسام زي البروتوتايب اللي المستخدم بعته."""

from decimal import Decimal

from django.test import TestCase

from pa.models import PaCarSample, PaSample
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class PaSectionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self, who="admin"):
        return client_for(self.fx["users"][who], language="ar")

    def test_all_pages_open(self):
        c = self._client()
        for path in ("/pa/", "/pa/trucks/", "/pa/trucks/?grade=61.5", "/pa/cubes/?grade=43",
                     "/pa/jerrycans/?grade=61.5", "/pa/floor/", "/pa/loading/",
                     "/pa/unloaded/", "/pa/receive/", "/pa/trucks/history/?grade=61.5"):
            with self.subTest(path=path):
                self.assertEqual(c.get(path).status_code, 200)

    def test_grade_tiles_lead_to_the_grid(self):
        r = self._client().get("/pa/trucks/")
        self.assertContains(r, "61.5%")
        self.assertContains(r, "43%")
        self.assertContains(r, "?grade=61.5")

    def test_cube_row_status_names_the_missing_field(self):
        r = PaSample(kind="cube", grade="43", number="C-9")
        self.assertEqual(r.missing(), "العدد")
        r.qty = 12
        self.assertEqual(r.missing(), "التحليل")
        r.ca, r.so4, r.p2o5, r.density = Decimal("0.2"), Decimal("1.8"), Decimal("61.5"), Decimal("1.7")
        self.assertEqual(r.missing(), "صاحب القرار")
        r.decided_by = "مسؤول"
        self.assertEqual(r.missing(), "")
        self.assertEqual(r.status, "انتظار")
        r.decision = "ok"
        self.assertEqual(r.status, "✅ مطابق")
        r.decision = "no"
        self.assertEqual(r.status, "⛔ غير مطابق")

    def test_car_needs_start_sample_and_weight(self):
        car = PaSample.objects.create(kind="car", grade="61.5", number="أ ب ج 1")
        self.assertEqual(car.missing(), "تحليل عينة البداية")
        start = PaCarSample.objects.create(record=car, position="start", slot=0,
                                           ca=Decimal("0.2"), so4=Decimal("1.8"),
                                           p2o5=Decimal("61.5"), density=Decimal("1.7"))
        car.decision = "ok"
        self.assertEqual(car.missing(), "الوزن")
        car.unit_weight = Decimal("25")
        car.decided_by = "مسؤول"
        self.assertEqual(car.missing(), "")
        self.assertEqual(car.status, "✅ تم التحميل")
        car.not_analyzed = True
        self.assertEqual(car.status, "⛔ لم تحلل")

    def test_jerry_can_total_weight(self):
        j = PaSample.objects.create(kind="jerry", grade="61.5", number="J-1",
                                    qty=200, unit_weight=Decimal("35"))
        self.assertEqual(j.total_weight, Decimal("7000"))
        self.assertEqual(j.remaining, 200)

    def test_saving_a_row_from_the_form(self):
        c = self._client()
        r = c.post("/pa/row/save/", {
            "kind": "cube", "grade": "61.5", "number": "C-77", "qty": "20",
            "ca": "0.2", "so4": "1.8", "p2o5": "61.5", "density": "1.7",
            "decision": "ok", "decided_by": "مسؤول تجربة",
            "back": "/pa/cubes/?grade=61.5",
        })
        self.assertEqual(r.status_code, 302)
        row = PaSample.objects.get(number="C-77")
        self.assertEqual(row.status, "✅ مطابق")
        self.assertFalse(row.saved)

    def test_a_row_without_a_number_is_never_saved(self):
        """السطر الجديد مش بيتحفظ في قاعدة البيانات غير لما يكون له رقم."""
        c = self._client()
        r = c.post("/pa/row/save/", {"kind": "car", "grade": "61.5",
                                     "back": "/pa/trucks/?grade=61.5"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(PaSample.objects.filter(kind="car").count(), 0)
        # ولما يكتب رقم، السطر بيتحفظ
        c.post("/pa/row/save/", {"kind": "car", "grade": "61.5", "number": "أ ب ج 9",
                                 "back": "/pa/trucks/?grade=61.5"})
        car = PaSample.objects.get(kind="car")
        self.assertEqual(car.number, "أ ب ج 9")

    def test_the_draft_row_is_shown_but_not_stored(self):
        """الجدول فيه سطر فاضي جاهز للكتابة، ومن غير أي صف في قاعدة البيانات."""
        c = self._client()
        grid = c.get("/pa/trucks/?grade=61.5")
        self.assertContains(grid, "سطر جديد — مش محفوظ")
        self.assertContains(grid, "امسح السطر")
        self.assertEqual(PaSample.objects.count(), 0)

    def test_the_draft_does_not_repeat_after_a_blank_row_exists(self):
        """لو فيه سطر محفوظ من غير رقم، مش بنضيف سطر جديد تاني."""
        PaSample.objects.create(kind="car", grade="61.5", number="")
        grid = self._client().get("/pa/trucks/?grade=61.5")
        self.assertNotContains(grid, "سطر جديد — مش محفوظ")

    def test_commit_saves_complete_rows_only(self):
        PaSample.objects.create(kind="cube", grade="43", number="C-1", qty=5,
                                ca=Decimal("1"), so4=Decimal("1"), p2o5=Decimal("43"),
                                density=Decimal("1.4"), decision="ok", decided_by="مسؤول")
        PaSample.objects.create(kind="cube", grade="43", number="C-2")
        r = self._client().post("/pa/row/commit/", {"kind": "cube", "grade": "43",
                                                    "back": "/pa/cubes/?grade=43"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(PaSample.objects.get(number="C-1").saved)
        self.assertFalse(PaSample.objects.get(number="C-2").saved)

    def test_floor_counts_matching_stock_only(self):
        PaSample.objects.create(kind="cube", grade="61.5", number="C-1", qty=20,
                                ca=Decimal("1"), so4=Decimal("1"), p2o5=Decimal("61.5"),
                                density=Decimal("1.7"), decision="ok", decided_by="م",
                                saved=True, loaded_qty=8)
        PaSample.objects.create(kind="cube", grade="61.5", number="C-2", qty=6,
                                ca=Decimal("1"), so4=Decimal("1"), p2o5=Decimal("61.5"),
                                density=Decimal("1.7"), decision="no", decided_by="م", saved=True)
        r = self._client().get("/pa/floor/")
        self.assertEqual(r.status_code, 200)
        cells = [c for row in r.context["table"] for c in row["cells"]]
        self.assertEqual(cells[0], 12)   # 20 - 8 محمّل
        self.assertEqual(cells[1], 0)

    def test_loading_reduces_available_and_locks(self):
        row = PaSample.objects.create(kind="jerry", grade="43", number="J-1", qty=100,
                                      unit_weight=Decimal("35"), ca=Decimal("1"), so4=Decimal("1"),
                                      p2o5=Decimal("43"), density=Decimal("1.4"),
                                      decision="ok", decided_by="م", saved=True)
        c = self._client()
        r = c.post("/pa/load/", {"id": row.pk, "qty": "40"})
        self.assertEqual(r.status_code, 302)
        row.refresh_from_db()
        self.assertEqual(row.loaded_qty, 40)
        self.assertEqual(row.remaining, 60)
        # أكتر من المتاح مرفوض
        c.post("/pa/load/", {"id": row.pk, "qty": "500"})
        row.refresh_from_db()
        self.assertEqual(row.loaded_qty, 40)

    def test_unloaded_lists_rejected_cars_with_reason(self):
        PaSample.objects.create(kind="car", grade="43", number="د هـ و 2", saved=True,
                                not_analyzed=True)
        r = self._client().get("/pa/unloaded/")
        self.assertContains(r, "د هـ و 2")
        self.assertContains(r, "غير مطابق ولم يتم التحليل")

    def test_extra_sample_add_and_delete(self):
        car = PaSample.objects.create(kind="car", grade="61.5", number="س ص ع 3")
        c = self._client()
        c.post("/pa/row/extra/", {"id": car.pk, "pos": "start", "action": "add",
                                  "back": "/pa/trucks/?grade=61.5"})
        self.assertEqual(car.samples.filter(position="start").count(), 1)
        c.post("/pa/row/extra/", {"id": car.pk, "pos": "start", "action": "del", "slot": "1",
                                  "back": "/pa/trucks/?grade=61.5"})
        self.assertEqual(car.samples.filter(position="start").count(), 0)

    def test_receiving_reads_real_dcp_movements(self):
        """استلام البجزات بيقرا حركتين DCP حقيقيتين، كل واحدة لوحدها."""
        from datetime import date
        from dcp.models.church import ChurchAcidIssue, ChurchIndustrialIssue

        ChurchAcidIssue.objects.create(date=date(2026, 12, 28), source="broom", quantity=7, shift_no=2)
        ChurchAcidIssue.objects.create(date=date(2026, 12, 29), source="industrial", quantity=3, shift_no=1)
        ChurchIndustrialIssue.objects.create(date=date(2026, 12, 27), quantity=11, shift_no=1)
        before = ChurchAcidIssue.objects.count()
        r = self._client().get("/pa/receive/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "رصيد الكنسة")
        self.assertContains(r, "رصيد الصناعى")
        self.assertContains(r, "28/12/2026")
        self.assertContains(r, "29/12/2026")
        self.assertContains(r, "تسليم البجزات الصناعى للمخزن")
        self.assertContains(r, "27/12/2026")
        # قراءة بس: الشاشة ما بتكتبش في DCP
        self.assertEqual(ChurchAcidIssue.objects.count(), before)

    def test_dcp_is_not_touched(self):
        """الشاشات الجديدة جوّه PA بس — مفيش أي رابط لـDCP."""
        r = self._client().get("/pa/trucks/?grade=61.5")
        self.assertNotContains(r, "/entry/")
        self.assertNotContains(r, "/records/")
