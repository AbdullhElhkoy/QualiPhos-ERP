"""سجل المصانع: تسجيل واحد لكل مصنع، وكل حاجة بتتولد منه.

التسجيل بيحدد: الكارت في الرئيسية، وبادئة الرابط، والاسم بالعربي والإنجليزي،
والأدوار اللي تدخل المصنع، وشاشته الرئيسية.

- مصنع GCC جديد = سطر واحد في جدول المصانع (gcc.Plant) باسمه وأدوّاره،
  وكارتّه ورابطه وشاشته بتطلع لوحدها من التسجيل.
- نوع مصنع جديد زي DCP (شاشات مستقلة) = تسجيل ثابت هنا + شاشاته.
"""

from dataclasses import dataclass, field

from django.urls import reverse

from gcc import models as gcc_models


@dataclass(frozen=True)
class PlantEntry:
    code: str
    name_ar: str
    name_en: str
    prefix: str
    home: str
    home_kwargs: dict = field(default_factory=dict)
    hint_ar: str = ""
    hint_en: str = ""
    roles: tuple = ()
    kind: str = "gcc"
    is_dcp: bool = False

    def allows(self, user):
        """الأدوار المسموح لها تدخل المصنع؛ فاضية = كل المستخدمين."""
        if not getattr(user, "is_authenticated", False):
            return False
        if not self.roles or getattr(user, "is_superuser", False):
            return True
        return getattr(user, "role", "") in self.roles

    def name(self, lang):
        return self.name_ar if lang == "ar" else (self.name_en or self.code)

    def hint(self, lang):
        return self.hint_ar if lang == "ar" else self.hint_en

    @property
    def url(self):
        return reverse(self.home, kwargs=self.home_kwargs)


# DCP: شاشاته مستقلة، فالتسجيل هنا ثابت والرابط /dcp/.
DCP = PlantEntry(
    code="DCP",
    name_ar="ثنائي فوسفات الكالسيوم",
    name_en="Di-calcium phosphate",
    prefix="/dcp/",
    home="portal:dcp_home",
    kind="dcp",
    is_dcp=True,
)


# PA: مصنع حمض الفسفوريك — شاشاته مستقلة زي DCP، وبيبدأ فاضي.
PA = PlantEntry(
    code="PA",
    name_ar="حمض الفسفوريك",
    name_en="PA",
    prefix="/pa/",
    home="pa:pa_home",
    kind="pa",
)


# المستخدمين: مش مصنع، بس كارت في نفس الصفحة، وللأدمن بس.
USERS = PlantEntry(
    code="users",
    name_ar="إدارة المستخدمين والصلاحيات",
    name_en="User management and permissions",
    hint_ar="إضافة الحسابات وتعديلها",
    hint_en="Add and edit accounts",
    prefix="/users/",
    home="accounts:users",
    roles=("admin",),
    kind="users",
)


# النسخة الكاملة: مش مصنع، كارت في نفس الصفحة، لصاحب صلاحية admin.backup.
BACKUP = PlantEntry(
    code="backup",
    name_ar="نسخة احتياطية",
    name_en="Full backup",
    hint_ar="تنزيل ملف فيه كل بيانات البرنامج",
    hint_en="Download a file with all the data",
    prefix="/backup/",
    home="portal:backup_page",
    kind="backup",
)


def from_row(row):
    """تسجيل مصنع GCC من سطره في جدول المصانع."""
    return PlantEntry(
        code=row.code,
        name_ar=row.name_ar,
        name_en=row.name_en,
        prefix=f"/gcc/{row.code}/",
        home="gcc:home",
        home_kwargs={"plant_code": row.code},
        roles=tuple(row.roles_list),
        kind="gcc",
    )


def active():
    """كل المصانع المفعّلة، بالترتيب — من غير تصفية أدوار."""
    out = [DCP, PA]
    for row in gcc_models.Plant.objects.filter(is_dcp=False, is_active=True).order_by("code"):
        out.append(from_row(row))
    return out


def entries(user=None):
    """المصانع المفعّلة اللي المستخدم ده يقدر يدخلها."""
    return [entry for entry in active() if entry.allows(user)]


def cards(user=None):
    """كروت الرئيسية: المصانع، وبعدهم المستخدمين لو المستخدم من الأدمن."""
    out = entries(user)
    if USERS.allows(user):
        out.append(USERS)
    if getattr(user, "is_authenticated", False) and user.can("admin.backup", "view"):
        out.append(BACKUP)
    return out


def get(code):
    """تسجيل مصنع بكوده — أو None لو مش مفعّل/مش موجود."""
    for entry in active():
        if entry.code.lower() == (code or "").lower():
            return entry
    return None
