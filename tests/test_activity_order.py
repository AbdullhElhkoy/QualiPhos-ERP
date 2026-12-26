"""سجل النشاط: الصفوف اللي ليها نفس الوقت لازم تطلع بترتيب ثابت.

بج قديم موجود من قبل التقسيم (REFACTOR_NOTES.md القسم 8): `_activity_stream`
كانت بترتّب على الوقت بس، من غير كسر تعادل. الصفوف اللي ليها نفس الوقت كانت
بتطلع بترتيب الجهة اللي رجّعت الصفوف، والـPaginator بياخد أول 30 صف، فمحتوى
الصفحة الأولى كان بيختلف من محرك للتاني. الاختبار ده بيثبّت المفتاح التاني.
"""

from datetime import datetime
import zoneinfo

from django.test import TestCase

from dcp.models import SalesNotification
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


# بعد وقت بيانات الاختبار (10:00) عشان الصفين يطلعوا فوق في الصفحة الأولى.
SAME_TIME = datetime(2026, 12, 25, 11, 0, tzinfo=zoneinfo.ZoneInfo("Africa/Cairo"))


class ActivityOrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_rows_with_the_same_time_keep_a_fixed_order(self):
        user = self.fx["users"]["notice_user"]
        with frozen_time():
            first = SalesNotification.objects.create(
                kind="export", number=8871, customer_name="ترتيب أول", created_by=user,
            )
            second = SalesNotification.objects.create(
                kind="export", number=8872, customer_name="ترتيب تاني", created_by=user,
            )
        # نفس الوقت بالظبط: مفيش أي فرق غير الترتيب اللي المفروض يبقى ثابت.
        SalesNotification.objects.filter(pk__in=[first.pk, second.pk]).update(created_at=SAME_TIME)

        html = client_for(self.fx["users"]["admin"]).get("/activity/").content.decode()

        self.assertIn("رقم 8871", html)
        self.assertIn("رقم 8872", html)
        self.assertLess(
            html.index("رقم 8872"), html.index("رقم 8871"),
            "الصفين ليهم نفس الوقت، فالترتيب لازم يمشي على المفتاح التاني (الأكبر الأول)",
        )
