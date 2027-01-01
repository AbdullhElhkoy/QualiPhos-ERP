"""صلاحيات الأدمن: بيمسك كل مفتاح بقاعدة، من غير صف في الداتابيز.

وكمان مين بياخد المفتاح الجديد prep.delete افتراضيًا.
"""

from django.test import TestCase

from accounts.models import Permission, User
from accounts.permissions import default_grants


class AdminHoldsEveryKeyTests(TestCase):
    def test_admin_holds_a_key_with_no_stored_rows(self):
        admin = User.objects.create_user(
            username="adm-new-key", password="x", role=User.ROLE_ADMIN
        )
        self.assertFalse(admin.perms.exists())
        self.assertTrue(admin.can("prep.delete", "edit"))

    def test_inactive_admin_holds_nothing(self):
        admin = User.objects.create_user(
            username="adm-inactive", password="x",
            role=User.ROLE_ADMIN, is_active=False,
        )
        self.assertFalse(admin.can("prep.delete", "edit"))

    def test_non_admin_without_rows_holds_nothing(self):
        user = User.objects.create_user(
            username="sp-no-rows", password="x", role=User.ROLE_SPECIALIST
        )
        self.assertFalse(user.can("prep.delete", "edit"))

    def test_non_admin_with_explicit_grant_still_gets_it(self):
        user = User.objects.create_user(
            username="sp-granted", password="x", role=User.ROLE_SPECIALIST
        )
        Permission.objects.create(
            user=user, section="prep.delete",
            can_view=True, can_add=True, can_edit=True,
        )
        self.assertTrue(user.can("prep.delete", "edit"))


class PrepDeleteDefaultsTests(TestCase):
    def _keys(self, role):
        user = User(username=f"u-{role}", role=role)
        return {key: (view, add, edit) for key, view, add, edit in default_grants(user)}

    def test_department_head_gets_prep_delete_by_default(self):
        rows = self._keys(User.ROLE_DEPARTMENT_HEAD)
        self.assertIn("prep.delete", rows)
        self.assertTrue(rows["prep.delete"][2], "رئيس القسم لازم يقدر يحذف")

    def test_manager_and_shift_head_do_not_get_it(self):
        # default_grants بترجّع صف لكل مفتاح، بس بقيم False لغير رئيس القسم
        for role in (User.ROLE_MANAGER, User.ROLE_SHIFT_HEAD):
            view, add, edit = self._keys(role)["prep.delete"]
            self.assertFalse(edit, role)
