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


class FloorTickTests(TestCase):
    """الصرف بالمربعات: علّم على البجزات المتاحة واضغط صرف المحدد."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["admin"], language="ar")

    def _floor(self):
        from dcp.views.church_views import _floor_bags
        return _floor_bags()

    def _rows(self):
        from dcp.views.church_views import _floor_bag_rows
        return _floor_bag_rows()

    def test_only_available_rows_have_a_checkbox(self):
        html = self._client().get("/entry/church-production/acid/").content.decode("utf-8")
        available = [row for row in self._rows() if row["state"] == "available"]
        self.assertTrue(available)
        for row in available:
            self.assertIn(f'value="{row["key"]}"', html)
        for row in self._rows():
            if row["state"] != "available":
                self.assertNotIn(f'value="{row["key"]}"', html)

    def test_ticking_one_bag_issues_it_and_takes_it_off_the_floor(self):
        floor = self._floor()
        code = sorted(floor)[0]
        number = sorted(floor[code])[0]
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        with frozen_time():
            response = self._client().post(
                "/entry/church-production/acid/",
                {"source": "floor", "bag": [f"{code}:{number}"], "note": ""},
                follow=True,
            )
        self.assertIn("اتصرف", response.content.decode("utf-8"))
        self.assertEqual(ChurchAcidIssue.objects.filter(source="floor").count(), before + 1)
        issue = ChurchAcidIssue.objects.filter(source="floor").latest("id")
        self.assertEqual(issue.c_number, code)
        self.assertEqual(issue.bag_numbers, str(number))
        self.assertEqual(issue.quantity, 1)
        self.assertNotIn(number, self._floor().get(code, set()))

    def test_ticking_two_c_numbers_makes_two_entries(self):
        floor = self._floor()
        codes = sorted(floor)
        self.assertGreaterEqual(len(codes), 2, "محتاج رقمي C على الأرضية في بيانات الاختبار")
        keys = [f"{codes[0]}:{sorted(floor[codes[0]])[0]}", f"{codes[1]}:{sorted(floor[codes[1]])[0]}"]
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        with frozen_time():
            self._client().post(
                "/entry/church-production/acid/",
                {"source": "floor", "bag": keys, "note": ""},
                follow=True,
            )
        self.assertEqual(ChurchAcidIssue.objects.filter(source="floor").count(), before + 2)
        made = list(ChurchAcidIssue.objects.filter(source="floor").order_by("-id")[:2])
        self.assertEqual({issue.c_number for issue in made}, {codes[0], codes[1]})
        self.assertTrue(all(issue.quantity == 1 for issue in made))

    def test_a_tampered_row_is_refused_and_nothing_is_created(self):
        before = ChurchAcidIssue.objects.filter(source="floor").count()
        with frozen_time():
            response = self._client().post(
                "/entry/church-production/acid/",
                {"source": "floor", "bag": ["99C:424242"], "note": ""},
                follow=True,
            )
        self.assertIn("مش على أرضية الإنتاج", response.content.decode("utf-8"))
        self.assertEqual(ChurchAcidIssue.objects.filter(source="floor").count(), before)


class FloorAvailableOnlyTests(TestCase):
    """شاشة صرف البجزات: المتاح بس، والأحدث فوق."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self):
        return client_for(self.fx["users"]["admin"], language="ar")

    def _page(self):
        return self._client().get("/entry/church-production/acid/").content.decode("utf-8")

    def _floor_block(self):
        """الـHTML بتاع جدول أرضية الإنتاج بس — الصفحة فيها جداول تانية."""
        html = self._page()
        start = html.index('class="dcp-table floor-bags"')
        return html[start:html.index("</table>", start)]

    def _rows(self):
        from dcp.views.church_views import _floor_bag_rows
        return _floor_bag_rows()

    def test_only_available_bags_are_listed(self):
        rows = self._rows()
        available = [row for row in rows if row["state"] == "available"]
        hidden = [row for row in rows if row["state"] != "available"]
        self.assertTrue(available, "لازم يبقى فيه بجزات متاحة في الـfixtures")
        self.assertTrue(hidden, "لازم يبقى فيه حالات تانية عشان الاختبار يعنى حاجة")
        block = self._floor_block()
        for row in hidden:
            self.assertNotIn(f'value="{row["key"]}"', block)
        self.assertNotIn("اتسلّمت للمخزن", block)
        self.assertNotIn("اتعبّت شكاير", block)
        self.assertNotIn("اتصرفت لمصنع حمض الفسفوريك", block)
        self.assertEqual(block.count('name="bag"'), len(available))

    def test_newest_bag_first(self):
        import re
        block = self._floor_block()
        numbers = [int(value) for value in re.findall(r'<td class="cb-cell num">(\d+)</td>', block)]
        self.assertTrue(numbers)
        self.assertEqual(numbers, sorted(numbers, reverse=True))

    def test_a_bag_that_changes_state_drops_off(self):
        from dcp.views.church_views import _floor_bags
        floor = _floor_bags()
        code = sorted(floor)[0]
        number = sorted(floor[code])[0]
        key = f"{code}:{number}"
        self.assertIn(f'value="{key}"', self._page())
        with frozen_time():
            self._client().post(
                "/entry/church-production/acid/",
                {"source": "floor", "bag": [key], "note": ""},
                follow=True,
            )
        self.assertNotIn(f'value="{key}"', self._page())
