"""الصلاحيات: كل شاشة مسجلة، والجديد بيتسجل لوحده مقفول، والقراءة بس ما بتحفظش."""

from django.test import TestCase

from accounts.models import Permission, User
from accounts.permissions import (
    all_route_names, auto_key, auto_label, auto_sections, ensure_auto_sections,
    form_groups, granted_set, save_perms, unmapped_names,
)
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time


class RouteCoverageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_every_route_is_registered_in_the_map_or_explicitly_open(self):
        """شاشة جديدة من غير تسجيل = التيست ده بيفشل ويقول اسمها."""
        missing = unmapped_names()
        self.assertEqual(
            missing, [],
            "شاشات في الـurlconf مش متسجلة في accounts/permissions.py: " + "، ".join(missing),
        )

    def test_the_route_list_is_not_empty(self):
        names = all_route_names()
        self.assertGreater(len(names), 100)
        self.assertIn("preparation_waste", names)

    def test_a_new_screen_is_registered_closed_for_every_account(self):
        added = ensure_auto_sections(["brand_new_screen"])
        self.assertEqual(added, [auto_key("brand_new_screen")])
        rows = Permission.objects.filter(section=auto_key("brand_new_screen"))
        self.assertEqual(rows.count(), User.objects.filter(is_active=True).count())
        for row in rows:
            self.assertFalse(row.can_view or row.can_add or row.can_edit)
        manager = self.fx["users"]["manager"]
        self.assertFalse(manager.can(auto_key("brand_new_screen"), "view"))

    def test_the_automatic_section_has_a_readable_label(self):
        self.assertEqual(auto_label("packing_shift_pdf"), "packing shift pdf")
        self.assertEqual(auto_key("packing_shift_pdf"), "auto.packing_shift_pdf")

    def test_the_seed_mirrors_todays_access(self):
        users = self.fx["users"]
        # الأخصائي بيدخل الإنتاج والتجهيز
        self.assertTrue(users["specialist"].can("prod.entry", "view"))
        self.assertTrue(users["specialist"].can("prep.sacks_local", "add"))
        # ومش بيدخل إدارة المستخدمين ولا يعدّل المواصفة
        self.assertFalse(users["specialist"].can("admin.users", "view"))
        self.assertFalse(users["specialist"].can("set.spec", "edit"))
        # رئيس القسم بيعدّل المواصفة، والمدير كمان
        self.assertTrue(users["dept_head"].can("set.spec", "edit"))
        self.assertTrue(users["manager"].can("set.spec", "edit"))
        # الإخطارات: صاحب صلاحية الإخطارات والمدراء بس
        self.assertTrue(users["notice_user"].can("sales.export", "edit"))
        self.assertFalse(users["specialist"].can("sales.export", "edit"))
        # إدارة المستخدمين للأدمن
        self.assertTrue(users["admin"].can("admin.users", "edit"))
        self.assertFalse(users["manager"].can("admin.users", "edit"))
        # الحساب المقفول ما بيدخلش حاجة
        self.assertFalse(users["inactive"].can("prod.entry", "view"))


class UserFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _admin(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        client.raise_request_exception = True
        return client

    def test_the_form_lists_every_group(self):
        target = self.fx["users"]["specialist"]
        html = self._admin().get(f"/users/{target.pk}/edit/").content.decode()
        self.assertIn('name="perm"', html)
        for title in ("الإنتاج", "التجهيز", "التحميل", "الإدارة"):
            self.assertIn(title, html)
        self.assertIn("set.spec:edit", html)

    def test_saving_the_form_grants_and_revokes(self):
        target = self.fx["users"]["specialist"]

        class FakePost(dict):
            def getlist(self, key):
                return self.get(key, [])

        class FakeRequest:
            POST = FakePost(perm=["prod.entry:view", "prod.entry:add", "set.spec:edit"])

        save_perms(FakeRequest, target)
        self.assertTrue(target.can("prod.entry", "add"))
        self.assertTrue(target.can("set.spec", "edit"))
        self.assertFalse(target.can("prod.entry", "edit"))
        self.assertFalse(target.can("load.bulk", "add"))
        self.assertIn("prod.entry:view", granted_set(target))
        self.assertTrue(any(title == "الإنتاج" for title, _ in form_groups()))


class EditWithoutAddTests(TestCase):
    """شاشة عندها «تعديل» من غير «إضافة»: الحفظ فيها لازم يعدي لصاحب التعديل."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_saving_a_screen_that_has_edit_but_no_add_is_allowed(self):
        user = self.fx["users"]["dept_head"]
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.can("set.cnumber", "edit"))
        self.assertFalse(user.can("set.cnumber", "add"))
        client = client_for(user, language="ar")
        client.raise_request_exception = True
        response = client.post("/cnumber/", {
            "start_number": "1", "current_number": "12",
            "tons_per_step": "10000", "tons_counted": "250",
        })
        self.assertEqual(response.status_code, 302)

    def test_a_specialist_still_cannot_save_it(self):
        user = self.fx["users"]["specialist"]
        self.assertFalse(user.can("set.cnumber", "edit"))
        client = client_for(user, language="ar")
        client.raise_request_exception = True
        response = client.post("/cnumber/", {
            "start_number": "1", "current_number": "12",
            "tons_per_step": "10000", "tons_counted": "250",
        })
        self.assertEqual(response.status_code, 403)


class ReadOnlyCannotWriteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def test_a_view_only_account_gets_403_on_a_post(self):
        user = self.fx["users"]["shift_head"]
        Permission.objects.filter(user=user, section="load.bags_local").update(
            can_view=True, can_add=False, can_edit=False,
        )
        client = client_for(user, language="ar")
        client.raise_request_exception = True
        self.assertEqual(client.get("/entry/loading/bags-local/").status_code, 200)
        response = client.post("/entry/loading/bags-local/", {
            "customer": "1", "numbers": "2", "row_kind": ["بالتات"],
            "row_gross": ["10500"], "row_net": ["10000"],
        })
        self.assertEqual(response.status_code, 403)

    def test_an_account_without_the_permission_gets_403(self):
        user = self.fx["users"]["specialist"]
        Permission.objects.filter(user=user, section="admin.users").update(
            can_view=False, can_add=False, can_edit=False,
        )
        client = client_for(user, language="ar")
        client.raise_request_exception = True
        self.assertEqual(client.get("/users/").status_code, 403)
