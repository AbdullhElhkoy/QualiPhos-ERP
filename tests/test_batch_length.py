"""أطوال الحقول النصية في الإخطار: الزيادة بتترفض برسالة بدل ما تعمل 500 على PostgreSQL."""

from django.contrib.messages import get_messages
from django.test import TestCase

from dcp.models import SalesNotification
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, seed_random

LONG = "X" * 44          # أطول من customer_code (30) وأطول من batch_no (40)
BATCH_OK = "Y" * 40      # بالظبط طول batch_no


class BatchLengthTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.client = client_for(self.fx["users"]["notice_user"], language="ar")
        self.client.raise_request_exception = True

    def _payload(self, batch, code="C-9"):
        return {
            "number": "77", "date": "2026-12-25", "country": "السعودية", "pi": "G900",
            "purchase_request": "PR-9", "customer_name": "شركة أكمي", "customer_code": code,
            "sales_order": "SO-9", "packing_code": "PK-9", "packing_desc": "وصف",
            "sticker_url": "", "pallets": "pallets", "container_cap": "20", "sacks": "500",
            "bags": "20", "notes": "", "batch_no": batch, "pro_date": "2026-12",
            "exp_date": "2028-12", "item_code": ["400001076"], "item_qty": ["40"],
            "item_note": [""], "inst_pi": ["G900"], "inst_batch": [batch],
            "inst_qty": ["40"], "inst_bags": ["20"], "inst_sacks": ["500"],
            "inst_pallets": ["pallets"], "inst_container": ["20"], "inst_pro": ["2026-12"],
            "inst_exp": ["2028-12"], "inst_note": [""],
        }

    def _post(self, batch, code="C-9"):
        with frozen_time():
            return self.client.post("/sales/export/new/", self._payload(batch, code), secure=True)

    def test_a_batch_longer_than_the_column_is_rejected(self):
        response = self._post(LONG)
        said = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertEqual(response.status_code, 200, said)
        self.assertTrue(any("الباتش" in m and "أطول من 40" in m for m in said), said)
        self.assertFalse(SalesNotification.objects.filter(number=77).exists())

    def test_a_customer_code_longer_than_thirty_characters_is_rejected(self):
        """ده اللي بيعمل 500 فعلاً في الإنتاج: العمود varchar(30)."""
        response = self._post(BATCH_OK, code=LONG)
        said = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertEqual(response.status_code, 200, said)
        self.assertTrue(any("كود العميل" in m and "أطول من 30" in m for m in said), said)
        self.assertFalse(SalesNotification.objects.filter(number=77).exists())

    def test_a_batch_at_the_column_length_is_accepted(self):
        response = self._post(BATCH_OK)
        self.assertIn(response.status_code, (200, 302))
        notice = SalesNotification.objects.filter(number=77).first()
        self.assertIsNotNone(notice)
        self.assertEqual(notice.instalments.first().batch_no, BATCH_OK)

    def test_the_batch_input_is_capped_in_the_page(self):
        with frozen_time():
            body = self.client.get("/sales/export/new/", secure=True).content.decode()
        self.assertIn('name="inst_batch"', body)
        self.assertIn('maxlength="40"', body)
