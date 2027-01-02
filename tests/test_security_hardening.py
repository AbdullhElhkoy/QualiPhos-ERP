"""التقوية الأمنية: XSS، وعدّاد الدخول، والباب، والإعدادات، والسجل.

كل اختبار هنا بيقفل ثغرة اتلقطت في مراجعة أمنية على الكود، عشان ما ترجعش
تاني في تعديل جاي.
"""

import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import time_machine
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from auditlog.models import AuditEvent, LoginAttempt, PasswordChangeRequired
from dcp.models import SalesNotification
from tests.fixtures_data import PASSWORDS, build_fixtures
from tests.support import FROZEN_NOW, client_for, frozen_time, seed_random

PAYLOAD = '</script><img src=x onerror="alert(1)">'
# نفس المعنى بس جوه حد varchar(30) — PG بيرفض الأطول
PAYLOAD_SHORT = '</script><img>'
NEW_PASSWORD = "Str0ng-Passw0rd-77"


class ScriptJsonTests(TestCase):
    """نص المستخدم جوه <script> ما يقفلش التاج (XSS مخزّن)."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        self.notification = SalesNotification.objects.create(
            kind="export", number=9001, customer_name=PAYLOAD, country=PAYLOAD,
            notes=PAYLOAD, customer_code=PAYLOAD_SHORT, purchase_request=PAYLOAD,
            sales_order=PAYLOAD, batch_no=PAYLOAD,
        )

    def test_json_blobs_do_not_close_the_script_tag(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        for path in ("/entry/loading/bags-export/", "/entry/preparation/bags_export/"):
            with self.subTest(path=path):
                body = client.get(path).content.decode("utf-8")
                self.assertNotIn("</script><img", body)
                self.assertIn("\\u003C/script>", body)

    def test_sales_print_escapes_the_fields(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        body = client.get(f"/sales/{self.notification.pk}/print/").content.decode("utf-8")
        self.assertNotIn("<img src=x", body)
        self.assertIn("&lt;/script&gt;", body)

    def test_the_helper_escapes_every_less_than(self):
        from dcp.views.common_views import json_for_script

        encoded = json_for_script({"name": "<b>x</b>", "n": 1})
        self.assertNotIn("<", encoded)
        self.assertEqual(json.loads(encoded), {"name": "<b>x</b>", "n": 1})


class LoginThrottleTests(TestCase):
    """الدخول: ٥ محاولات غلط، وبعدها قفل ١٥ دقيقة بيفتح لوحده."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def _fail(self, client, username, times):
        for _ in range(times):
            client.post("/login/", {"username": username, "password": "wrong-password"})

    def test_the_sixth_attempt_is_held(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["admin"].username, 5)
            response = client.post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS})
            self.assertEqual(response.status_code, 429)
            self.assertTrue(response.headers.get("Retry-After"))
            self.assertGreater(int(response.headers["Retry-After"]), 0)

    def test_a_locked_account_still_answers_a_correct_password_with_429(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["manager"].username, 5)
            response = client.post("/login/", {"username": self.fx["users"]["manager"].username, "password": PASSWORDS})
            self.assertEqual(response.status_code, 429)

    def test_another_account_from_the_same_place_is_not_locked(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["chemist"].username, 5)
            response = client.post("/login/", {"username": self.fx["users"]["supervisor"].username, "password": PASSWORDS})
            self.assertEqual(response.status_code, 302)

    def test_the_hold_opens_by_itself(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["admin"].username, 5)
            self.assertEqual(
                client.post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS}).status_code, 429
            )
        with time_machine.travel(FROZEN_NOW + timedelta(minutes=16), tick=False):
            response = client.post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS})
            self.assertEqual(response.status_code, 302)
            self.assertFalse(LoginAttempt.objects.filter(key__startswith=self.fx["users"]["admin"].username + "|").exists())

    def test_a_good_login_clears_the_counter(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["admin"].username, 4)
            self.assertEqual(
                client.post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS}).status_code, 302
            )
            self._fail(client_for(), self.fx["users"]["admin"].username, 4)
            self.assertEqual(
                client_for().post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS}).status_code, 302
            )

    def test_the_hold_is_recorded_for_the_admin(self):
        client = client_for()
        with time_machine.travel(FROZEN_NOW, tick=False):
            self._fail(client, self.fx["users"]["admin"].username, 5)
        self.assertTrue(AuditEvent.objects.filter(kind=AuditEvent.KIND_SECURITY).exists())


class SetupGuardTests(TestCase):
    """شاشة أول حساب ما تتفتحش لمجرد إن مفيش مدير نشط."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_setup_redirects_when_accounts_exist(self):
        client = client_for()
        self.assertEqual(client.get("/setup/").status_code, 302)

    def test_setup_stays_closed_even_without_an_active_manager(self):
        User.objects.filter(
            role__in=User.MANAGING_ROLES
        ).update(is_active=False, role=User.ROLE_SPECIALIST)
        client = client_for()
        response = client.get("/setup/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login/")


class OpenRedirectTests(TestCase):
    """`?next=` ما يودّيش على موقع برّه بعد الدخول."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_an_outside_next_is_ignored(self):
        client = client_for()
        response = client.post(
            "/login/?next=https://evil.example/steal",
            {"username": self.fx["users"]["admin"].username, "password": PASSWORDS},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_an_inside_next_is_used(self):
        client = client_for()
        response = client.post(
            "/login/?next=/records/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS}
        )
        self.assertEqual(response.headers["Location"], "/records/")


@override_settings(ORIGIN_SHARED_SECRET="s3cr3t-between-worker-and-app")
class OriginSecretTests(TestCase):
    """الأصل على onrender ما يبقاش باب تاني جنب الوكيل."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_a_request_without_the_header_is_not_found(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        self.assertEqual(client.get("/records/").status_code, 404)

    def test_a_request_with_the_header_works(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.get("/records/", HTTP_X_ORIGIN_SECRET="s3cr3t-between-worker-and-app")
        self.assertEqual(response.status_code, 200)

    def test_the_health_check_path_stays_open_for_get(self):
        client = client_for()
        self.assertEqual(client.get("/login/").status_code, 200)

    def test_a_login_post_without_the_header_is_not_found(self):
        client = client_for()
        response = client.post("/login/", {"username": self.fx["users"]["admin"].username, "password": PASSWORDS})
        self.assertEqual(response.status_code, 404)


class SecurityHeaderTests(TestCase):
    def test_the_content_security_policy_is_sent(self):
        response = client_for().get("/login/")
        policy = response.headers.get("Content-Security-Policy", "")
        self.assertIn("object-src 'none'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertIn("default-src 'self'", policy)

    def test_the_policy_can_be_turned_off_by_setting(self):
        with override_settings(CONTENT_SECURITY_POLICY=""):
            response = client_for().get("/login/")
            self.assertNotIn("Content-Security-Policy", response.headers)


class AuditTrailTests(TestCase):
    """النسخ الاحتياطية وتغييرات الحسابات بتتسجل باسم صاحبها وعنوانه."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_a_backup_download_is_recorded_and_shown(self):
        admin = self.fx["users"]["admin"]
        client = client_for(admin, language="ar")
        self.assertEqual(client.post("/backup/download/").status_code, 200)
        event = AuditEvent.objects.filter(kind=AuditEvent.KIND_BACKUP).first()
        self.assertIsNotNone(event)
        self.assertEqual(event.actor, admin)
        self.assertTrue(event.detail)
        self.assertIn("تنزيل نسخة كاملة", event.detail)
        feed = client.get("/activity/").content.decode("utf-8")
        self.assertIn("تنزيل نسخة كاملة", feed)

    def test_an_account_change_is_recorded(self):
        admin = self.fx["users"]["admin"]
        target = self.fx["users"]["specialist_b"]
        client = client_for(admin, language="ar")
        client.post(f"/users/{target.pk}/toggle/")
        event = AuditEvent.objects.filter(kind=AuditEvent.KIND_USER).first()
        self.assertIsNotNone(event)
        self.assertIn(target.username, event.detail)

    def test_a_new_account_is_recorded(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.post("/users/new/", {
            "full_name": "حساب جديد", "username": "new_guy", "role": User.ROLE_SPECIALIST,
            "password": NEW_PASSWORD, "perm": ["prod.entry:view", "rep.records:view"],
        })
        self.assertTrue(User.objects.filter(username="new_guy").exists())
        self.assertTrue(
            AuditEvent.objects.filter(kind=AuditEvent.KIND_USER, detail__contains="new_guy").exists()
        )


class PasswordChangeTests(TestCase):
    """علامة «لازم تغيّر كلمة السر» مطفية افتراضيًا، وبتشتغل لما تتفتح."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def _create(self, username):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.post("/users/new/", {
            "full_name": "مستخدم", "username": username, "role": User.ROLE_SPECIALIST,
            "password": NEW_PASSWORD, "perm": ["prod.entry:view", "rep.records:view"],
        })
        return User.objects.get(username=username)

    def test_the_flag_is_set_but_inert_by_default(self):
        user = self._create("flag_off_user")
        self.assertTrue(PasswordChangeRequired.objects.filter(user=user).exists())
        client = client_for(user, language="ar")
        self.assertEqual(client.get("/records/").status_code, 200)

    @override_settings(FORCE_PASSWORD_CHANGE=True)
    def test_the_flag_redirects_when_the_setting_is_on(self):
        user = self._create("flag_on_user")
        client = client_for(user, language="ar")
        response = client.get("/records/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/account/password/")

    @override_settings(FORCE_PASSWORD_CHANGE=True)
    def test_changing_the_password_clears_the_flag(self):
        user = self._create("flag_change_user")
        client = client_for(user, language="ar")
        response = client.post("/account/password/", {
            "current": NEW_PASSWORD, "password": "An0ther-Good-Pass", "confirm": "An0ther-Good-Pass",
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(PasswordChangeRequired.objects.filter(user=user).exists())
        self.assertEqual(client.get("/records/").status_code, 200)

    def test_an_admin_reset_ends_the_old_sessions(self):
        user = self.fx["users"]["specialist"]
        victim = client_for(user, language="ar")
        self.assertEqual(victim.get("/records/").status_code, 200)
        admin = client_for(self.fx["users"]["admin"], language="ar")
        admin.post(f"/users/{user.pk}/password/", {"password": "R3set-By-Admin-Pass"})
        self.assertEqual(victim.get("/records/").status_code, 302)


class ChatTileTests(TestCase):
    """كروت المحادثات الشخصية: الرقم بيتقارن كامل، مش كجزء من نص."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_a_room_that_merely_contains_the_number_is_not_listed(self):
        from dcp.models import ChatRoom
        from dcp.views import _chat_rooms

        first = User.objects.create_user(username="u1", password=PASSWORDS)
        other = User.objects.create_user(username="u2", password=PASSWORDS)
        # مفتاح فيه رقم المستخدم كجزء من رقم أكبر: البحث القديم بـcontains كان بيلاقيه.
        other_room = ChatRoom.objects.create(
            kind=ChatRoom.KIND_DM, dm_key=f"{first.pk}1-{other.pk}2"
        )
        mine = [row["room"].pk for row in _chat_rooms(first)]
        self.assertNotIn(other_room.pk, mine)


class LogoutTests(TestCase):
    """الخروج ما ينفعش يتنفذ من صفحة على موقع تاني."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_a_cross_site_logout_is_refused(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.get("/logout/", HTTP_SEC_FETCH_SITE="cross-site")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(client.get("/").status_code, 200)

    def test_a_same_site_logout_works(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.get("/logout/", HTTP_SEC_FETCH_SITE="same-origin")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login/")


class FailClosedSettingsTests(SimpleTestCase):
    """الإعدادات بتقف لو المفتاح ناقص، والقايمة المسموحة مش \"*\"."""

    def _run(self, extra_env):
        env = {
            key: value for key, value in os.environ.items()
            if key not in ("DJANGO_SECRET_KEY", "DJANGO_DEBUG", "DATABASE_URL")
        }
        env.update({"DJANGO_DEBUG": "0", "PYTHONPATH": str(Path(settings.BASE_DIR))})
        env.update(extra_env)
        return subprocess.run(
            [sys.executable, "-c",
             "import config.settings as s; print(s.ALLOWED_HOSTS); print(s.SECRET_KEY)"],
            cwd=str(settings.BASE_DIR), env=env, capture_output=True, text=True, timeout=60,
        )

    def test_the_app_refuses_to_start_without_a_secret_key(self):
        result = self._run({})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY is missing", result.stderr)

    def test_the_default_allowed_hosts_is_not_a_wildcard(self):
        result = self._run({"DJANGO_SECRET_KEY": "a-real-key-for-this-check"})
        self.assertEqual(result.returncode, 0, result.stderr)
        first_line = result.stdout.splitlines()[0]
        self.assertNotIn("'*'", first_line)
        self.assertIn("qualiphos-erp.onrender.com", first_line)


class SpecSheetTypeTests(TestCase):
    """صورة المواصفة بتتقدم كصورة، مش بنوع من القاعدة."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_the_content_type_is_an_image(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.get("/spec/sheet.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "image/png")
