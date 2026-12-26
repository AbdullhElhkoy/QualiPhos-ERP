"""فلترة نوع الباتش بتتقري من مفتاح ثابت، مش من النص المعروض.

تسمية الـoptgroup بتتقلب مع اللغة (محلي/تصدير ← Local/Export)، وكانت الفلترة
بتقارن النص العربي، فبتكسر في الوضع الإنجليزي. النوع بقى على data-kind
(export/local — نفس قيم الموديل، والأزرار في الواجهة بتعرضها Dom/Exp)،
والنص المعروض للعرض بس.

الاختبار ده بنيوي: بيقفل إن السكربت بيقرا data-kind وإن مفيش مقارنة على النص
العربي، وإن الـoptgroups نفسها شايلة المفتاح — في العربي والإنجليزي.
"""

from pathlib import Path

from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils import translation

TEMPLATES = Path(__file__).resolve().parent.parent / "dcp" / "templates" / "dcp"


class BatchKindFilterTests(SimpleTestCase):
    def test_the_toggle_reads_the_kind_key_in_both_languages(self):
        for language in ("ar", "en"):
            with self.subTest(language=language):
                with translation.override(language):
                    html = render_to_string("dcp/_batch_kind_toggle.html", {})
                self.assertIn("group.dataset.kind", html)
                self.assertNotIn("indexOf('تصدير')", html)
                self.assertNotIn("indexOf('محلي')", html)

    def test_the_optgroups_carry_the_kind_key(self):
        source = (TEMPLATES / "packing_classify.html").read_text(encoding="utf-8")
        self.assertIn('data-kind="local"', source)
        self.assertIn('data-kind="export"', source)
