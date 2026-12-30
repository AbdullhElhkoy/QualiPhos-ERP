"""الأصول الموثوقة للـCSRF: الوكيل على Workers لازم يكون منها."""

from django.conf import settings
from django.test import SimpleTestCase

WORKER_ORIGIN = "https://qualiphos-proxy.abdullhelkholy149.workers.dev"


class CsrfTrustedOriginTests(SimpleTestCase):
    def test_worker_origin_is_trusted(self):
        self.assertIn(WORKER_ORIGIN, settings.CSRF_TRUSTED_ORIGINS)

    def test_the_onrender_origins_stay_trusted(self):
        for origin in ("https://dcp-evergrow.onrender.com", "https://qualiphos-erp.onrender.com"):
            with self.subTest(origin=origin):
                self.assertIn(origin, settings.CSRF_TRUSTED_ORIGINS)

    def test_no_duplicates(self):
        self.assertEqual(
            len(settings.CSRF_TRUSTED_ORIGINS),
            len(set(settings.CSRF_TRUSTED_ORIGINS)),
        )
