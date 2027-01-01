"""أطوال حقول الإخطار: الحد بالظبط يتقبل، والحد + 1 يترفض، ومفيش أي كتابة عند الرفض.

الأعمدة: customer_code = 30، batch_no = 40 (في الإخطار والدفعة). الحدود بتتقري من
الموديل نفسه، فالتست بيمشي على أي حد.
"""

import datetime

from django.contrib.messages import get_messages
from django.test import TestCase

from dcp.models import SalesInstalment, SalesNotification
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random

CODE_LIMIT = SalesNotification._meta.get_field("customer_code").max_length
BATCH_LIMIT = SalesInstalment._meta.get_field("batch_no").max_length


class SalesFieldLengthTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["notice_user"], language="ar")
        self.client.raise_request_exception = True

    # ---- أدوات ----
    def _export_payload(self, number, code, batch, name="شركة أكمي", note="ملاحظة محفوظة"):
        return {
            "number": str(number), "date": "2026-12-25", "country": "السعودية", "pi": f"G{number}",
            "purchase_request": "PR-9", "customer_name": name, "customer_code": code,
            "sales_order": "SO-9", "packing_code": "PK-9", "packing_desc": "وصف",
            "sticker_url": "", "pallets": "pallets", "container_cap": "20", "sacks": "500",
            "bags": "20", "notes": note, "batch_no": batch, "pro_date": "2026-12",
            "exp_date": "2028-12", "item_code": ["400001076"], "item_qty": ["40"],
            "item_note": [""], "inst_pi": [f"G{number}"], "inst_batch": [batch],
            "inst_qty": ["40"], "inst_bags": ["20"], "inst_sacks": ["500"],
            "inst_pallets": ["pallets"], "inst_container": ["20"], "inst_pro": ["2026-12"],
            "inst_exp": ["2028-12"], "inst_note": [""],
        }

    def _local_payload(self, code, name="عميل محلي"):
        return {"customer_name": name, "customer_code": code, "notes": "ملاحظة محلية"}

    def _post(self, path, payload):
        with frozen_time():
            return self.client.post(path, payload, secure=True)

    def _said(self, response):
        return [str(m) for m in get_messages(response.wsgi_request)]

    # ---- تصدير: إضافة ----
    def test_export_new_accepts_the_limit_and_rejects_one_over(self):
        ok = self._post("/sales/export/new/", self._export_payload(501, "C" * CODE_LIMIT, "B" * BATCH_LIMIT))
        self.assertEqual(ok.status_code, 302, self._said(ok))
        self.assertTrue(SalesNotification.objects.filter(number=501).exists())

        bad = self._post("/sales/export/new/", self._export_payload(502, "C" * (CODE_LIMIT + 1), "B" * BATCH_LIMIT))
        self.assertEqual(bad.status_code, 200)
        self.assertTrue(any("كود العميل" in m and str(CODE_LIMIT) in m for m in self._said(bad)), self._said(bad))
        self.assertFalse(SalesNotification.objects.filter(number=502).exists())
        self.assertFalse(SalesInstalment.objects.filter(pi="G502").exists())

    def test_export_new_rejects_a_batch_one_over_the_limit(self):
        bad = self._post("/sales/export/new/", self._export_payload(503, "C-1", "B" * (BATCH_LIMIT + 1)))
        self.assertEqual(bad.status_code, 200)
        self.assertTrue(any("الباتش" in m and str(BATCH_LIMIT) in m for m in self._said(bad)), self._said(bad))
        self.assertFalse(SalesNotification.objects.filter(number=503).exists())
        self.assertFalse(SalesInstalment.objects.filter(pi="G503").exists())

    # ---- تصدير: تعديل ----
    def test_export_edit_accepts_the_limit_and_rejects_one_over(self):
        # إخطار جديد من غير تجهيز: الإخطار اللي في الفيكستشرز عليه تجهيز فمينفعش يتعدل
        with frozen_time():
            notice = SalesNotification.objects.create(
                kind="export", number=505, date=datetime.date(2026, 12, 25),
                country="السعودية", pi="G505", customer_name="شركة أكمي", customer_code="C-505",
                batch_no="B-505", created_by=self.fx["users"]["notice_user"],
            )
            SalesInstalment.objects.create(notification=notice, pi="G505", batch_no="B-505", quantity=40)
        payload = self._export_payload(notice.number, "C" * CODE_LIMIT, "B" * BATCH_LIMIT)
        ok = self._post(f"/sales/{notice.pk}/edit/", payload)
        self.assertEqual(ok.status_code, 302, self._said(ok))

        bad = self._post(f"/sales/{notice.pk}/edit/", self._export_payload(notice.number, "C" * (CODE_LIMIT + 1), "B" * BATCH_LIMIT))
        self.assertEqual(bad.status_code, 200)
        notice.refresh_from_db()
        self.assertEqual(notice.customer_code, "C" * CODE_LIMIT)   # القيمة القديمة ما اتلمستش

    # ---- محلي: إضافة وتعديل ----
    def test_local_new_accepts_the_limit_and_rejects_one_over(self):
        ok = self._post("/sales/local/new/", self._local_payload("C" * CODE_LIMIT))
        self.assertEqual(ok.status_code, 302, self._said(ok))
        self.assertTrue(SalesNotification.objects.filter(kind="local", customer_code="C" * CODE_LIMIT).exists())

        bad = self._post("/sales/local/new/", self._local_payload("C" * (CODE_LIMIT + 1), name="عميل مرفوض"))
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(SalesNotification.objects.filter(customer_name="عميل مرفوض").exists())

    def test_local_edit_accepts_the_limit_and_rejects_one_over(self):
        notice = SalesNotification.objects.filter(kind="local").first()
        self.assertIsNotNone(notice)
        ok = self._post(f"/sales/{notice.pk}/edit/", self._local_payload("C" * CODE_LIMIT, name=notice.customer_name))
        self.assertEqual(ok.status_code, 302, self._said(ok))
        notice.refresh_from_db()
        self.assertEqual(notice.customer_code, "C" * CODE_LIMIT)

        bad = self._post(f"/sales/{notice.pk}/edit/", self._local_payload("C" * (CODE_LIMIT + 1), name=notice.customer_name))
        self.assertEqual(bad.status_code, 200)
        notice.refresh_from_db()
        self.assertEqual(notice.customer_code, "C" * CODE_LIMIT)

    # ---- شرط ٢: الفورم يرجع بقيم المستخدم ----
    def test_a_rejected_form_comes_back_with_what_the_user_typed(self):
        payload = self._export_payload(
            504, "C" * (CODE_LIMIT + 1), "B" * BATCH_LIMIT,
            name="اسم كتبه المستخدم", note="ملاحظة كتبها المستخدم",
        )
        payload["sales_order"] = "SO-كتبه-المستخدم"
        bad = self._post("/sales/export/new/", payload)
        body = bad.content.decode()
        self.assertEqual(bad.status_code, 200)
        self.assertIn("اسم كتبه المستخدم", body)
        self.assertIn("ملاحظة كتبها المستخدم", body)
        self.assertIn("SO-كتبه-المستخدم", body)
        self.assertIn("C" * (CODE_LIMIT + 1), body)
        self.assertFalse(SalesNotification.objects.filter(number=504).exists())
