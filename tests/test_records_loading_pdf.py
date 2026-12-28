"""The loading record section has no table; its PDF must still render.

Before this fix, /records/loading/export.pdf reached reportlab with zero columns
and raised ``ValueError: Table must have at least a row and column`` (HTTP 500).
"""

from django.test import TestCase

from accounts.models import User
from accounts.permissions import grant_defaults


class LoadingRecordsPdfTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="pdf_check", password="Passw0rd!2026", role=User.ROLE_MANAGER
        )
        grant_defaults(self.user)
        self.client.force_login(self.user)

    def test_loading_records_pdf_renders(self):
        response = self.client.get("/records/loading/export.pdf", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertGreater(len(response.content), 1000)

    def test_loading_records_xlsx_still_works(self):
        response = self.client.get("/records/loading/export.xlsx", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
