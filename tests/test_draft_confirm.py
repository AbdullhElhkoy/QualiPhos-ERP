"""المسودة وملخص ما قبل الحفظ: الملفات والتركيب والسمات على شاشات الإدخال."""

from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "dcp" / "templates" / "dcp"

# (template, data-draft) — كل شاشة إدخال لازم تكون عليها السمات التلاتة.
ENTRY_FORMS = {
    "production.html": "production",
    "production_classify.html": "classify",
    "delivery_bags.html": "delivery-bags",
    "delivery_sacks.html": "delivery-sacks",
    "delivery_bags_edit.html": "delivery-bags-edit",
    "delivery_sacks_edit.html": "delivery-sacks-edit",
    "preparation_sheet.html": "preparation",
    "loading_bags_export.html": "loading-bags-export",
    "loading_bags_local.html": "loading-bags-local",
    "loading_bulk.html": "loading-bulk",
    "loading_sacks_export.html": "loading-sacks-export",
    "loading_sacks_local.html": "loading-sacks-local",
}


class DraftScriptTests(SimpleTestCase):
    def test_draft_script_exists_and_keeps_its_contract(self):
        js = (ROOT / "dcp" / "static" / "dcp" / "draft.js").read_text(encoding="utf-8")
        self.assertIn("form[data-draft]", js)
        self.assertIn("localStorage.setItem", js)
        self.assertIn("qp-draft:", js)
        self.assertIn("qp-pending", js)

    def test_confirm_script_exists_and_reads_the_title(self):
        js = (ROOT / "dcp" / "static" / "dcp" / "confirm.js").read_text(encoding="utf-8")
        self.assertIn("dataset.confirm", js)
        self.assertIn("عدد الأطنان المكتوبة", js)
        self.assertIn("window.confirm", js)

    def test_base_loads_confirm_before_draft(self):
        html = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        confirm_at = html.find("dcp/confirm.js")
        draft_at = html.find("dcp/draft.js")
        self.assertGreater(confirm_at, -1)
        self.assertGreater(draft_at, -1)
        self.assertLess(confirm_at, draft_at)


class EntryFormAttributeTests(SimpleTestCase):
    def test_every_entry_form_carries_the_three_attributes(self):
        for name, draft in ENTRY_FORMS.items():
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            with self.subTest(template=name):
                self.assertIn(f'data-draft="{draft}"', html)
                self.assertIn("data-confirm=", html)
                self.assertIn('data-user="{{ request.user.pk }}"', html)
