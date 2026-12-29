"""أقسام مصنع حمض الفسفوريك (PA).

كل قسم بيبدأ فاضي. قسم «استلام بجزات من DCP» فاضي بالكامل، والتلاتة التانية
فيهم مربعين للتركيزين 61.5% و43% — من غير أي بيانات أو نماذج.
"""

from django.utils.translation import gettext_lazy as _

# التركيزان اللي بتتقسم عليهم الأقسام اللي لسه بتتبني
GRADES = ("61.5%", "43%")

# (الرمز في الرابط، الاسم العربي، الاسم الإنجليزي، عليه مربعات التركيز؟)
SECTIONS = [
    ("receive-dcp", _("استلام بجزات من DCP"), "Bags received from DCP", False),
    ("trucks", _("تحميل عربيات"), "Truck loading", True),
    ("jerrycans", _("تعبئة جراكن"), "Jerrycan packing", True),
    ("cubes", _("تعبئة مكعبات"), "Cube packing", True),
]


def get(section):
    """القسم بكوده، أو None لو مش موجود."""
    for key, name_ar, name_en, tiles in SECTIONS:
        if key == section:
            return {"key": key, "name_ar": name_ar, "name_en": name_en, "tiles": tiles}
    return None
