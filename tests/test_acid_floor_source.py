"""أرضية الإنتاج في مصادر صرف حمض الفسفوريك: رقم C وأرقام البجزات إجباريين."""

from django.test import TestCase

from dcp.models import Bag, ChurchAcidIssue
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class AcidFloorSourceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _post(self, **data):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            return client.post("/entry/church-production/acid/", data, follow=True)

    def _floor_bag(self):
        """بجزة على الأرضية: ليها رقم C، مش متسلّمة ولا متعبّية."""
        from dcp.views.church_views import _floor_bags
        floor = _floor_bags()
        self.assertTrue(floor, "مفيش بجزات على الأرضية في بيانات الاختبار")
        code = sorted(floor)[0]
        return code, sorted(floor[code])[0]

    def test_the_floor_source_is_offered_with_its_c_numbers(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        html = client.get("/entry/church-production/acid/").content.decode("utf-8")
        self.assertIn("أرضية الإنتاج", html)
        code, _number = self._floor_bag()
        self.assertIn(f'value="{code}"', html)

    def test_floor_issue_without_bag_numbers_is_refused(self):
        code, _number = self._floor_bag()
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        response = self._post(source="floor", c_number=code, bag_numbers="", note="")
        self.assertIn("اكتب أرقام البجزات", response.content.decode("utf-8"))
        self.assertEqual(ChurchAcidIssue.objects.filter(source="floor").count(), before)

    def test_a_bag_that_is_not_on_the_floor_is_refused(self):
        code, number = self._floor_bag()
        # رقم مش موجود على الأرضية تحت رقم الـC ده
        missing = number + 500
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        response = self._post(source="floor", c_number=code, bag_numbers=str(missing), note="")
        self.assertIn("مش على أرضية الإنتاج", response.content.decode("utf-8"))
        self.assertEqual(ChurchAcidIssue.objects.filter(source="floor").count(), before)

    def test_a_valid_floor_issue_records_the_c_number_and_the_bags(self):
        code, number = self._floor_bag()
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        self._post(source="floor", c_number=code, bag_numbers=f"{number}، {number + 1}" if False else str(number), note="")
        issues = ChurchAcidIssue.objects.filter(source="floor")
        self.assertEqual(issues.count(), before + 1)
        issue = issues.order_by("-pk").first()
        self.assertEqual(issue.c_number, code)
        self.assertEqual(issue.bag_numbers, str(number))
        self.assertEqual(issue.quantity, 1)
        # والبجزة خرجت من المتاح
        from dcp.views.church_views import _floor_bags
        self.assertNotIn(number, _floor_bags().get(code, set()))

    def test_a_delivered_bag_is_not_on_the_floor(self):
        from dcp.models import Delivery, DeliveryLine
        from dcp.views.church_views import _floor_bags
        code, number = self._floor_bag()
        bag = Bag.objects.get(number=number, c_number=int(code))
        delivery = Delivery.objects.create(destination="STORE", report=bag.report)
        DeliveryLine.objects.create(delivery=delivery, bag=bag)
        self.assertNotIn(number, _floor_bags().get(code, set()))
