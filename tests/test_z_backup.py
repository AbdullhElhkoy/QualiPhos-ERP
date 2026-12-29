"""النسخة الكاملة: الأدمن بس، وملف .json.gz بيرجع كل البيانات."""

import gzip
import io
import json
import tempfile
import zipfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, TransactionTestCase

from accounts.models import Permission, User
from accounts.permissions import backfill_missing_permissions
from dcp.models import Bag, DeliveryLine
from tests.fixtures_data import build_fixtures
from tests.support import client_for, frozen_time, reset_sequences, seed_random


class BackupAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        reset_sequences()

    def test_the_admin_sees_the_page_and_the_button(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.get("/backup/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("تنزيل نسخة كاملة", response.content.decode("utf-8"))

    def test_a_non_admin_cannot_open_the_page(self):
        client = client_for(self.fx["users"]["specialist"], language="ar")
        self.assertEqual(client.get("/backup/").status_code, 403)

    def test_a_non_admin_cannot_download(self):
        client = client_for(self.fx["users"]["specialist"], language="ar")
        self.assertEqual(client.post("/backup/download/").status_code, 403)

    def test_an_admin_that_is_not_a_superuser_still_gets_in(self):
        """الزر للأدمن بدوره، مش للـsuperuser بس."""
        boss = User.objects.create_user(
            username="boss_admin", password="Passw0rd!2026", role=User.ROLE_ADMIN
        )
        backfill_missing_permissions()
        self.assertFalse(boss.is_superuser)
        self.assertTrue(boss.can("admin.backup", "view"))
        client = client_for(boss, language="ar")
        self.assertEqual(client.get("/backup/").status_code, 200)
        self.assertEqual(client.post("/backup/download/").status_code, 200)

    def test_any_user_with_the_box_ticked_can_use_it(self):
        """الصلاحية قابلة للتفعيل لأي حساب، مش الأدمن بس."""
        user = self.fx["users"]["specialist"]
        Permission.objects.update_or_create(
            user=user, section="admin.backup",
            defaults={"can_view": True, "can_add": True, "can_edit": False},
        )
        client = client_for(user, language="ar")
        self.assertEqual(client.get("/backup/").status_code, 200)
        response = client.post("/backup/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/gzip")

    def test_the_same_user_loses_it_when_the_box_is_unticked(self):
        user = self.fx["users"]["specialist"]
        Permission.objects.update_or_create(
            user=user, section="admin.backup",
            defaults={"can_view": False, "can_add": False, "can_edit": False},
        )
        client = client_for(user, language="ar")
        self.assertEqual(client.get("/backup/").status_code, 403)
        self.assertEqual(client.post("/backup/download/").status_code, 403)

    def test_a_manager_does_not_get_the_backup(self):
        manager = self.fx["users"]["manager"]
        self.assertFalse(manager.can("admin.backup", "view"))
        client = client_for(manager, language="ar")
        self.assertEqual(client.get("/backup/").status_code, 403)

    def test_a_new_permission_key_is_backfilled_without_touching_the_rest(self):
        target = self.fx["users"]["specialist"]
        Permission.objects.filter(user=target, section="admin.backup").delete()
        # صلاحية ظبطها حد من الفورم: لازم تفضل زي ما هي
        Permission.objects.filter(user=target, section="prod.entry").update(can_edit=False)
        self.assertFalse(target.can("admin.backup", "view"))
        added = backfill_missing_permissions()
        self.assertGreater(added, 0)
        self.assertFalse(target.can("admin.backup", "view"))   # الأخصائي مش أدمن
        self.assertFalse(target.can("prod.entry", "edit"))     # التعديل اللي اتشال فضل مشال
        self.assertTrue(target.can("prod.entry", "view"))
        admin = self.fx["users"]["admin"]
        Permission.objects.filter(user=admin, section="admin.backup").delete()
        backfill_missing_permissions()
        self.assertTrue(admin.can("admin.backup", "view"))

    def test_the_download_is_a_json_gz_with_the_right_name(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        response = client.post("/backup/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/gzip")
        self.assertIn('attachment; filename="qualiphos_', response["Content-Disposition"])
        self.assertTrue(response["Content-Disposition"].endswith('.json.gz"'))
        self.assertEqual(response["Cache-Control"], "no-store")
        data = json.loads(gzip.decompress(response.content).decode("utf-8"))
        labels = {row["model"] for row in data}
        self.assertIn("dcp.bag", labels)
        self.assertIn("accounts.user", labels)
        self.assertNotIn("auth.permission", labels)
        self.assertNotIn("contenttypes.contenttype", labels)


class BackupRoundTripTests(TransactionTestCase):
    def test_the_file_restores_every_row(self):
        with frozen_time():
            seed_random()
            fx = build_fixtures()
        client = client_for(fx["users"]["admin"], language="ar")
        response = client.post("/backup/download/")
        self.assertEqual(response.status_code, 200)
        counts = (Bag.objects.count(), DeliveryLine.objects.count())
        self.assertGreater(counts[0], 0)

        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.write(gzip.decompress(response.content))
        handle.close()
        try:
            call_command("flush", interactive=False, verbosity=0)
            self.assertEqual(Bag.objects.count(), 0)
            call_command("loaddata", handle.name, verbosity=0)
            self.assertEqual((Bag.objects.count(), DeliveryLine.objects.count()), counts)
        finally:
            Path(handle.name).unlink(missing_ok=True)


class ExcelBackupZip(TestCase):
    """باك أب إكسل: ZIP فيه كل ملفات الإكسل، وأي ملف يفشل يوقف التنزيل باسمه."""

    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            cls.fx = build_fixtures()

    def _client(self, who="admin"):
        return client_for(self.fx["users"][who], language="ar")

    def _zip(self, response):
        return zipfile.ZipFile(io.BytesIO(response.content))

    def test_the_button_is_on_the_backup_page(self):
        r = self._client().get("/backup/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "تنزيل باك أب إكسيل")

    def test_the_zip_carries_every_export_with_its_name(self):
        from dcp.backup_excel import files

        response = self._client().post("/backup/excel/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn('filename="backup-excel-', response["Content-Disposition"])
        self.assertTrue(response["Content-Disposition"].endswith('.zip"'))
        self.assertEqual(response["Cache-Control"], "no-store")

        archive = self._zip(response)
        expected = [name for name, _build in files(self.fx["users"]["admin"])]
        self.assertEqual(archive.namelist(), expected)
        self.assertEqual(len(expected), 28)
        for name in expected:
            inner = zipfile.ZipFile(io.BytesIO(archive.read(name)))
            self.assertIn("xl/workbook.xml", inner.namelist(), name)

    def test_every_loading_file_carries_its_columns(self):
        import openpyxl

        archive = self._zip(self._client().post("/backup/excel/"))
        names = [
            "loading-bags-export.xlsx", "loading-sacks-export.xlsx", "loading-bulk-export.xlsx",
            "loading-bags-local.xlsx", "loading-sacks-local.xlsx",
        ]
        for name in names:
            book = openpyxl.load_workbook(io.BytesIO(archive.read(name)))
            sheet = book.worksheets[0]
            headers = [cell.value for cell in sheet[3]]
            self.assertIn("التاريخ", headers, name)
            self.assertIn("الوقت", headers, name)
            self.assertGreaterEqual(sheet.max_column, 10, name)

    def test_the_records_file_carries_every_shift_not_just_the_current_one(self):
        from dcp.models import DcpReport

        archive = self._zip(self._client().post("/backup/excel/"))
        inner = zipfile.ZipFile(io.BytesIO(archive.read("records-production.xlsx")))
        sheets = [n for n in inner.namelist() if n.startswith("xl/worksheets/sheet")]
        self.assertEqual(len(sheets), DcpReport.objects.count())
        self.assertGreater(DcpReport.objects.count(), 1)

    def test_a_failing_file_stops_the_whole_download(self):
        from unittest import mock

        import dcp.backup_excel as backup

        def broken(user):
            return [("broken.xlsx", lambda: (_ for _ in ()).throw(RuntimeError("قسم مش موجود")))]

        with mock.patch.object(backup, "files", broken):
            response = self._client().post("/backup/excel/", follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "broken.xlsx")
        self.assertContains(response, "قسم مش موجود")

    def test_a_non_admin_cannot_download_the_zip(self):
        self.assertEqual(self._client("specialist").post("/backup/excel/").status_code, 403)
