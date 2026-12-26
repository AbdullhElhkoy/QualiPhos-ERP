"""قوايم إخطارات المبيعات: الأحدث الأول، وكسر تعادل ثابت.

بج قديم موجود من قبل التقسيم (REFACTOR_NOTES.md القسم 10): `sales_export_list`
و`sales_local_list` بيعملوا `filter(kind=...)` من غير `order_by`، فترتيب
الصفوف كان بيتبع الجهة، وعلى PostgreSQL كان بيتغيّر لما صف يتحدّث.
"""

from datetime import timedelta

from django.test import TestCase

from dcp.models import SalesNotification
from tests.fixtures_data import build_fixtures
from tests.support import FROZEN_TODAY, client_for, frozen_time


class SalesListOrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_export_list_is_newest_first_with_a_stable_tiebreak(self):
        user = self.fx["users"]["notice_user"]
        with frozen_time():
            # الرقم مش متبع لليوم: 7004 أقدم يوم، 6999 أحدث يوم — عشان الترتيب
            # يبان إنه على التاريخ مش على الرقم.
            SalesNotification.objects.create(
                kind="export", number=7004, date=FROZEN_TODAY - timedelta(days=1),
                customer_name="طلب أقدم", created_by=user,
            )
            SalesNotification.objects.create(
                kind="export", number=6999, date=FROZEN_TODAY,
                customer_name="طلب نفس اليوم أ", created_by=user,
            )
            SalesNotification.objects.create(
                kind="export", number=7001, date=FROZEN_TODAY,
                customer_name="طلب نفس اليوم ب", created_by=user,
            )

        html = client_for(self.fx["users"]["admin"]).get("/sales/export/").content.decode()

        for name in ("طلب أقدم", "طلب نفس اليوم أ", "طلب نفس اليوم ب"):
            self.assertIn(name, html)
        # نفس التاريخ: الأعلى pk الأول (طلب نفس اليوم ب اتخلق بعد أ)،
        # والتاريخ الأقدم ينزل تحت مهما كان رقمه.
        self.assertLess(html.index("طلب نفس اليوم ب"), html.index("طلب نفس اليوم أ"))
        self.assertLess(html.index("طلب نفس اليوم أ"), html.index("طلب أقدم"))
