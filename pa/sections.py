"""أقسام مصنع حمض الفسفوريك (PA) — زي تبويبات البروتوتايب.

سبع شاشات: Car / Cube / Jerry can / الأرضية / التحميل / عربيات لم يتم تحميلها /
استلام البيجزات. التلاتة الأولى بتتقسم على تركيزين (61.5% و43%).
"""

from django.utils.translation import gettext_lazy as _

# التركيزان اللي بتتقسم عليهم الأقسام
GRADES = ("61.5%", "43%")

# (الرمز في الرابط، الاسم العربي، الاسم الإنجليزي، عليه مربعات التركيز؟)
SECTIONS = [
    ("receive-dcp", _("استلام بجزات من DCP"), "Bags received from DCP", False),
    ("trucks", _("تحميل عربيات"), "Truck loading", True),
    ("jerrycans", _("تعبئة جراكن"), "Jerrycan packing", True),
    ("cubes", _("تعبئة مكعبات"), "Cube packing", True),
]

# شاشات مش في كروت المصنع بس موجودة في شريط التبويبات
EXTRA = [
    ("floor", _("الأرضية"), "Floor stock"),
    ("loading", _("التحميل"), "Loading"),
    ("unloaded", _("عربيات لم يتم تحميلها"), "Trucks not loaded"),
]

# التبويبات بترتيب البروتوتايب
TABS = [
    ("trucks", _("عربيات")),
    ("cubes", _("مكعبات")),
    ("jerrycans", _("جراكن")),
    ("floor", _("الأرضية")),
    ("loading", _("التحميل")),
    ("unloaded", _("عربيات لم يتم تحميلها")),
    ("receive-dcp", _("استلام البيجزات")),
]

# القسم ← نوع العينة في قاعدة البيانات
KIND_OF = {"trucks": "car", "cubes": "cube", "jerrycans": "jerry"}

GRADE_KEYS = {"61.5%": "61.5", "43%": "43"}


def get(section):
    """القسم بكوده، أو None لو مش موجود."""
    for key, name_ar, name_en, tiles in SECTIONS:
        if key == section:
            return {"key": key, "name_ar": name_ar, "name_en": name_en, "tiles": tiles}
    for key, name_ar, name_en in EXTRA:
        if key == section:
            return {"key": key, "name_ar": name_ar, "name_en": name_en, "tiles": False}
    return None
