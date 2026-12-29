"""PWA files, error pages, CSRF failure, chat polling and unread badges."""

import json
from pathlib import Path

from django.test import Client, RequestFactory, SimpleTestCase, TestCase

from dcp import errors, pwa
from tests.fixtures_data import build_fixtures
from tests.support import (
    client_for,
    frozen_time,
    normalize_text,
    response_snapshot,
    seed_random,
    store_or_compare,
)


class PwaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_pwa_files(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        for key, path in (
            ("manifest", "/manifest.json"),
            ("service_worker", "/sw.js"),
            ("assetlinks", "/.well-known/assetlinks.json"),
        ):
            with frozen_time():
                response = client.get(path)
                store_or_compare(f"pwa/{key}", {
                    "status": response.status_code,
                    "content_type": response.headers.get("Content-Type", ""),
                    "cache_control": response.headers.get("Cache-Control", ""),
                    "body": normalize_text(response.content.decode("utf-8", "replace")),
                })


class ErrorPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_404_page(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            response = client.get("/this-path-does-not-exist/")
            snapshot = response_snapshot(response)
        snapshot.pop("sha256", None)
        snapshot.pop("length", None)
        store_or_compare("errors/404", snapshot)

    def test_403_page(self):
        # A direct message between admin and the specialist, opened by someone else.
        client = client_for(self.fx["users"]["specialist_b"], language="ar")
        with frozen_time():
            response = client.get("/chat/3/")
            snapshot = response_snapshot(response)
        snapshot.pop("sha256", None)
        snapshot.pop("length", None)
        store_or_compare("errors/403", snapshot)

    def test_500_page(self):
        request = RequestFactory().get("/boom/")
        with frozen_time():
            response = errors.server_error(request)
        store_or_compare("errors/500", {
            "status": response.status_code,
            "body": normalize_text(response.content.decode("utf-8", "replace")),
        })

    def test_csrf_failure_on_login(self):
        client = Client(enforce_csrf_checks=True)
        with frozen_time():
            response = client.post("/login/", {"username": "admin", "password": "x"})
        store_or_compare("errors/csrf_login", {
            "status": response.status_code,
            "location": response.headers.get("Location", ""),
        })

    def test_csrf_failure_on_page(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.fx["users"]["admin"])
        with frozen_time():
            response = client.post("/theme/", {"theme": "dark"})
            snapshot = response_snapshot(response)
        snapshot.pop("sha256", None)
        snapshot.pop("length", None)
        store_or_compare("errors/csrf_page", snapshot)


class ChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_chat_poll_member(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        with frozen_time():
            response = client.get("/chat/1/poll/")
        store_or_compare("chat/poll_member", {
            "status": response.status_code,
            "content_type": response.headers.get("Content-Type", ""),
            "body": json.loads(response.content.decode("utf-8")),
        })

    def test_chat_poll_not_member(self):
        client = client_for(self.fx["users"]["specialist_b"], language="ar")
        with frozen_time():
            response = client.get("/chat/3/poll/")
        store_or_compare("chat/poll_not_member", {
            "status": response.status_code,
            "content": normalize_text(response.content.decode("utf-8", "replace")),
        })

    def test_unread_badge_drops_after_open(self):
        from dcp.models import ChatRead

        user = self.fx["users"]["specialist"]
        client = client_for(user, language="ar")
        with frozen_time():
            before = client.get("/")
            before_badge = _badge(before.content.decode("utf-8"))
            client.get("/chat/1/")
            after = client.get("/")
            after_badge = _badge(after.content.decode("utf-8"))
        store_or_compare("chat/unread_badge", {
            "before": before_badge,
            "after": after_badge,
            "read_rows": ChatRead.objects.filter(user=user).count(),
        })


def _badge(html):
    """The unread counter the header renders, or 0 when the badge is absent."""
    import re

    match = re.search(r'dcp-chat-badge[^>]*>\s*([0-9]+)\s*<', html)
    if match:
        return int(match.group(1))
    return 0


class ServiceWorkerRetryTests(SimpleTestCase):
    """الـservice worker بيعيد المحاولة قبل شاشة «لا يوجد اتصال»."""

    static_dir = Path(__file__).resolve().parents[1] / "dcp" / "static" / "dcp"

    def test_cache_version_is_bumped(self):
        self.assertIn("dcp-static-v3", pwa.SERVICE_WORKER)
        self.assertNotIn("dcp-static-v2", pwa.SERVICE_WORKER)

    def test_retrying_page_is_precached_with_offline_page(self):
        self.assertIn("/static/dcp/retrying.html", pwa.SERVICE_WORKER)
        self.assertIn("/static/dcp/offline.html", pwa.SERVICE_WORKER)

    def test_navigation_retries_before_giving_up(self):
        body = pwa.SERVICE_WORKER
        self.assertIn("navigateWithRetry", body)
        self.assertIn("NAV_TRIES", body)
        self.assertIn("await wait(NAV_DELAY_MS)", body)

    def test_offline_page_only_when_device_is_offline(self):
        self.assertIn("navigator.onLine === false", pwa.SERVICE_WORKER)

    def test_retrying_page_retries_itself(self):
        html = (self.static_dir / "retrying.html").read_text(encoding="utf-8")
        self.assertIn("جاري إعادة المحاولة", html)
        self.assertIn("qp-nav-retry", html)
        self.assertIn("location.reload()", html)

    def test_offline_page_keeps_its_wording(self):
        html = (self.static_dir / "offline.html").read_text(encoding="utf-8")
        self.assertIn("لا يوجد اتصال بالإنترنت", html)
        self.assertIn("حاول تاني", html)
