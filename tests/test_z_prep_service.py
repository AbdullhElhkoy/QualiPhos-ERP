"""طبقة خدمات التجهيز: التحقق بيفحص من غير ما يكتب، والحفظ بيكتب في transaction."""

from django.test import TestCase

from dcp.models import Preparation
from dcp.services import preparation as service
from tests.fixtures_data import build_fixtures
from tests.support import frozen_time


class PreparationServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _post(self, **extra):
        data = {"notice": "1", "pi": "G115"}
        data.update(extra)
        return data

    def _instalment(self):
        _no, _pi, notification, instalment, problems = service.resolve_notice(
            service._info("bags_export"), self._post()
        )
        self.assertEqual(problems, [])
        return notification, instalment

    def test_resolving_the_notice_and_pi(self):
        notification, instalment = self._instalment()
        self.assertEqual(notification.number, 1)
        self.assertEqual(instalment.pi, "G115")

    def test_a_missing_pi_is_a_problem(self):
        _no, _pi, _n, instalment, problems = service.resolve_notice(
            service._info("bags_export"), {"notice": "1", "pi": ""}
        )
        self.assertIsNone(instalment)
        self.assertIn("رقم الـ PI مطلوب.", problems)

    def test_validate_writes_nothing(self):
        notification, instalment = self._instalment()
        before = Preparation.objects.count()
        rows, problems = service.validate_rows(
            "bags_export", [{"ton": "2", "code": "12", "sacks": ""}], instalment, notification
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["bag"].number, 2)
        self.assertEqual(Preparation.objects.count(), before)

    def test_validate_reports_a_bad_ton_without_rows(self):
        notification, instalment = self._instalment()
        rows, problems = service.validate_rows(
            "bags_export", [{"ton": "12x", "code": "12", "sacks": ""}], instalment, notification
        )
        self.assertEqual(rows, [])
        self.assertTrue(problems)

    def test_save_rows_writes_them(self):
        notification, instalment = self._instalment()
        rows, _problems = service.validate_rows(
            "bags_export", [{"ton": "2", "code": "12", "sacks": ""}], instalment, notification
        )
        before = Preparation.objects.count()
        saved = service.save_rows(
            "bags_export", rows, notification, instalment, self.fx["users"]["shift_head"]
        )
        self.assertEqual(len(saved), 1)
        self.assertEqual(Preparation.objects.count(), before + 1)
        self.assertEqual(saved[0].section, "bags_export")
        self.assertEqual(saved[0].notification_id, notification.pk)
