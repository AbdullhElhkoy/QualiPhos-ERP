"""GCC sales notices: numbered per kind inside one plant, never across plants."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from accounts.permissions import grant_defaults
from gcc import models


class SalesNoticeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-sales", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.one, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        self.two, _ = models.Plant.objects.update_or_create(
            code="GCC2", defaults={"name_ar": "كلوريد الكالسيوم المحبب 2", "is_active": True})

    def url(self, name, *args, plant="GCC1"):
        return reverse(f"gcc:{name}", args=[plant, *args])

    def payload(self, **overrides):
        data = {
            "number": "1",
            "date": "2026-12-26",
            "country": "Egypt",
            "purchase_request": "PR-1",
            "customer_name": "ACME",
            "customer_code": "C-9",
            "sales_order": "SO-3",
            "packing_code": "PK-1",
            "packing_desc": "شكاير 25",
            "sticker": "0",
            "sticker_url": "",
            "pallets": "pallets",
            "notes": "",
            "item_code": ["400001076", ""],
            "item_qty": ["80", ""],
            "item_unit": ["TO", "TO"],
            "item_note": ["", ""],
            "inst_pi": ["G115", ""],
            "inst_batch": ["B-1", ""],
            "inst_qty": ["80", ""],
            "inst_bags": ["", ""],
            "inst_sacks": ["", ""],
            "inst_pallets": ["pallets", ""],
            "inst_container": ["25", ""],
            "inst_pro": ["2026-12-01", ""],
            "inst_exp": ["2028-12-01", ""],
            "inst_note": ["", ""],
        }
        data.update(overrides)
        return data

    def test_create_export_notice_with_items_and_instalments(self):
        response = self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        self.assertEqual(response.status_code, 200)
        notice = models.SalesNotice.objects.all_plants().get()
        self.assertEqual((notice.kind, notice.number), ("export", 1))
        self.assertEqual(notice.items.all_plants().count(), 1)
        self.assertEqual(notice.instalments.all_plants().count(), 1)
        # راس الإخطار بياخد قيم أول دفعة
        self.assertEqual(notice.pi, "G115")
        self.assertEqual(notice.batch_no, "B-1")
        self.assertEqual(notice.container_cap, "25")
        self.assertEqual(notice.plant_id, self.one.pk)

    def test_numbering_is_per_plant_and_kind(self):
        self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        duplicate = self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        self.assertContains(duplicate, "متسجل قبل كده")
        self.assertEqual(models.SalesNotice.objects.all_plants().count(), 1)

        other_kind = self.client.post(
            self.url("sales_new", "local"), self.payload(pi=""), follow=True)
        self.assertEqual(other_kind.status_code, 200)
        self.assertEqual(models.SalesNotice.objects.all_plants().count(), 2)

        other_plant = self.client.post(
            self.url("sales_new", "export", plant="GCC2"), self.payload(), follow=True)
        self.assertEqual(other_plant.status_code, 200)
        self.assertEqual(
            models.SalesNotice.objects.all_plants().filter(kind="export", number=1).count(), 2)

    def test_export_needs_pi_and_batch(self):
        response = self.client.post(
            self.url("sales_new", "export"), self.payload(inst_pi=[""], inst_batch=[""]), follow=True)
        self.assertContains(response, "PI مطلوب")
        self.assertContains(response, "الباتش مطلوب")
        self.assertEqual(models.SalesNotice.objects.all_plants().count(), 0)

    def test_local_notice_keeps_no_country_and_no_pi(self):
        self.client.post(
            self.url("sales_new", "local"),
            self.payload(pi="", inst_pi=[""], country="Egypt"), follow=True)
        notice = models.SalesNotice.objects.all_plants().get()
        self.assertEqual(notice.kind, "local")
        self.assertEqual(notice.country, "")
        self.assertEqual(notice.pi, "")

    def test_sticker_needs_a_link(self):
        response = self.client.post(
            self.url("sales_new", "export"), self.payload(sticker="1"), follow=True)
        self.assertContains(response, "رابط الاستيكر")
        self.assertEqual(models.SalesNotice.objects.all_plants().count(), 0)

    def test_notice_of_another_plant_is_404(self):
        self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        notice = models.SalesNotice.objects.all_plants().get()
        response = self.client.get(self.url("sales_view", notice.pk, plant="GCC2"))
        self.assertEqual(response.status_code, 404)

    def test_lists_do_not_mix_plants(self):
        self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        self.client.post(
            self.url("sales_new", "export", plant="GCC2"), self.payload(customer_name="OTHER"), follow=True)
        mine = self.client.get(self.url("sales_list", "export"))
        self.assertContains(mine, "ACME")
        self.assertNotContains(mine, "OTHER")
        theirs = self.client.get(self.url("sales_list", "export", plant="GCC2"))
        self.assertContains(theirs, "OTHER")
        self.assertNotContains(theirs, "ACME")

    def test_edit_logs_the_change(self):
        self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        notice = models.SalesNotice.objects.all_plants().get()
        self.assertEqual(models.SalesChange.objects.all_plants().count(), 1)
        self.client.post(
            self.url("sales_edit", notice.pk), self.payload(customer_name="ACME 2"), follow=True)
        changes = models.SalesChange.objects.all_plants().order_by("created_at", "id")
        self.assertEqual(changes.count(), 2)
        last = changes.last()
        self.assertEqual(last.kind, "edit")
        self.assertIn("اسم العميل", last.change_summary)
        self.assertIn("ACME 2", last.change_summary)

    def test_changes_stay_unseen_until_marked(self):
        self.client.post(self.url("sales_new", "export"), self.payload(), follow=True)
        home = self.client.get(self.url("sales_home"))
        self.assertContains(home, "إشعارات جديدة")
        self.client.post(self.url("sales_changes_seen"), follow=True)
        self.assertEqual(models.SalesChangeSeen.objects.count(), 1)
        home = self.client.get(self.url("sales_home"))
        self.assertNotContains(home, "إشعارات جديدة")

    def test_write_needs_the_notice_permission(self):
        plain = User.objects.create_user(username="gcc-plain", password="Passw0rd!2026")
        grant_defaults(plain)
        self.client.force_login(plain)
        response = self.client.get(self.url("sales_new", "export"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(models.SalesNotice.objects.all_plants().count(), 0)

    def test_sequence_follows_the_highest_number(self):
        self.client.post(self.url("sales_new", "export"), self.payload(number="7"), follow=True)
        counter = models.Sequence.objects.all_plants().get(
            kind=models.Sequence.KIND_ORDER_EXPORT, plant=self.one)
        self.assertEqual(counter.current, 8)
        form = self.client.get(self.url("sales_new", "export"))
        self.assertContains(form, 'value="8"')

    def test_home_links_to_the_notices(self):
        home = self.client.get(reverse("gcc:home", args=["GCC1"]))
        self.assertContains(home, reverse("gcc:sales_home", args=["GCC1"]))
