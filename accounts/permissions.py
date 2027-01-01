"""صلاحيات الحسابات: شجرة الشاشات، وخريطة الروابط، والميدلوير اللي بيقفلها.

كل شاشة في التطبيق لازم تكون مسجلة هنا: يا إما ليها مفتاح في TREE، يا إما
اسمها في OPEN (شاشة عامة مش محتاجة صلاحية). اختبار tests/test_z_permissions.py
بيعدّي على كل أسماء الروابط ويفشل لو فيه اسم مش في واحدة من الاتنين.
"""

from django.core.exceptions import PermissionDenied

# (المجموعة، [(المفتاح، الاسم، المتاح: v قراءة a إضافة e تعديل، أسماء الروابط)])
TREE = [
    ("الإنتاج", [
        ("prod.entry", "إنتاج البجزات", "vae", "production"),
        ("prod.classify", "التصنيف والتحليل", "vae", "production_classify classify_xlsx classify_pdf"),
        ("prod.bags", "كل البجزات", "vae", "all_bags all_bags_export all_bags_export_pdf"),
    ]),
    ("تعبئة الشكاير", [
        ("pack.sacks", "شيت التعبئة", "vae", "sacks"),
        ("pack.classify", "تصنيف الشكاير", "vae", "packing_classify"),
        ("pack.shift", "بجزات الوردية", "v", "packing_shift packing_shift_xlsx packing_shift_pdf"),
        ("pack.data", "بيانات الشكاير", "vae",
         "packing_sacks_data packing_sacks_data_local packing_sacks_data_export packing_sacks_side "
         "packing_sacks_xlsx packing_sacks_pdf"),
        ("pack.batches", "باتشات الشكاير", "vae", "packing_batches packing_batches_local packing_batches_export"),
        ("pack.spec", "مواصفة التعبئة", "vae", "packing_spec"),
    ]),
    ("التسليم", [
        ("dlv.bags", "تسليم البجزات", "vae", "delivery delivery_bags delivery_bags_edit delivery_bags_done"),
        ("dlv.sacks", "تسليم الشكاير", "vae", "delivery_sacks delivery_sacks_edit delivery_sacks_done"),
    ]),
    ("التجهيز", [
        ("prep.bags_export", "بجزات تصدير", "va", ""),
        ("prep.sacks_export", "شكاير تصدير", "va", ""),
        ("prep.sacks_local", "شكاير محلي", "va", ""),
        ("prep.delete", "حذف طن من التجهيز", "e", "preparation_delete"),
    ]),
    ("التحميل", [
        ("load.bags_export", "بجزات تصدير", "va", "loading_bags_export"),
        ("load.sacks_export", "شكاير تصدير", "va", "loading_sacks_export"),
        ("load.sacks_local", "شكاير محلي", "va", "loading_sacks_local"),
        ("load.bags_local", "بجزات محلي", "va", "loading_bags_local"),
        ("load.bulk", "بالك تصدير", "va", "loading_bulk"),
    ]),
    ("المرتجعات والمخزن", [
        ("ret.store_bags", "مرتجع مخزن: بجزات", "va", "return_store_bags return_confirm_bags return_apply_bags"),
        ("ret.store_sacks", "مرتجع مخزن: شكاير", "va", "return_store_sacks return_confirm_sacks return_apply_sacks"),
        ("ret.customers", "مرتجع العملاء", "vae", "return_customers customer_return_edit customer_return_delete"),
        ("ret.dispose", "التصرف في المرتجع", "vae", "customer_return_dispose customer_return_disposal_delete"),
        ("store.stock", "أرصدة المخزن", "v", "store_warehouse stock_export stock_section stock_detail"),
        ("store.waste", "هادر المخزن", "vae", "preparation_waste"),
    ]),
    ("إنتاج الكنسة", [
        ("church.production", "الإنتاج", "va", "church_production_new"),
        ("church.conversion", "التحويل", "va", "church_industrial_conversion"),
        ("church.issue", "صرف الصناعي", "va", "church_industrial_issue"),
        ("church.acid", "صرف الحامض", "va", "church_acid_issue"),
        ("church.waste_store", "كنسة المخزن", "va", "church_waste_store"),
        ("church.waste_prod", "كنسة الإنتاج", "va", "church_waste_production"),
    ]),
    ("الإخطارات", [
        ("sales.export", "إخطارات التصدير", "vae", "sales_export sales_export_new sales_new"),
        ("sales.local", "إخطارات المحلي", "vae", "sales_local sales_local_new sales_local_delete"),
        ("sales.orders", "متابعة الطلبيات", "v", "export_orders export_order_detail export_orders_state"),
        ("sales.list", "قايمة الإخطارات", "v", "sales_list sales_changes_seen"),
    ]),
    ("المواصفات والقوايم", [
        ("set.limits", "حدود التشغيل", "ve", "limits"),
        ("set.spec", "المواصفة", "vae", "spec spec_bags spec_sheet"),
        ("set.reasons", "الأسباب", "vae", "reasons"),
        ("set.cnumber", "رقم C", "ve", "cnumber_settings"),
        ("set.lists", "العملاء والدول", "vae", "lists"),
        ("set.items", "عناصر التحليل", "vae", "analysis_items"),
    ]),
    ("التقارير والسجلات", [
        ("rep.reports", "التقارير", "v", "reports reports_section reports_loading_section reports_xlsx reports_pdf"),
        ("rep.records", "البيانات المسجلة", "v", "records records_loading records_loading_section records_loading_xlsx records_loading_pdf records_section records_section_xlsx records_section_pdf"),
        ("rep.search", "البحث والقوايم", "v", "search listing listing_xlsx listing_print"),
        ("rep.activity", "سجل النشاط", "v", "activity_feed"),
        ("rep.ton_story", "قصة الطن", "v", "ton_story"),
    ]),
    ("الإدارة", [
        ("admin.users", "المستخدمين والصلاحيات", "vae", "users user_new edit_user set_password toggle_user"),
        ("admin.backup", "نسخة احتياطية", "va", "backup_page backup_download backup_excel"),
    ]),
]
SCREENS = {key: (label, acts) for _, items in TREE for key, label, acts, _ in items}
ROUTES = {name: key for _, items in TREE for key, _, _, names in items for name in names.split()}

# الإخطار نفسه (عرض/تعديل/طباعة) نوعه بيتحدد من السجل
NOTICE = {"sales_view", "sales_edit", "sales_print"}

GCC = [("home", "الرئيسية", "v"), ("shift", "الوردية", "vae"), ("production", "الإنتاج", "vae"),
       ("delivery", "التسليم", "va"), ("packing", "التعبئة", "va"), ("preparation", "التجهيز", "va"),
       ("loading", "التحميل", "va"), ("returns_store", "مرتجع المخزن", "va"),
       ("returns_customer", "مرتجع العملاء", "va"), ("sales", "الإخطارات", "vae"), ("reports", "التقارير", "v")]

# شاشات عامة: مفيش عليها صلاحية (دخول، خروج، تبديل اللغة، PWA، شات داخلي)
OPEN = {
    "church_production", "loading_section", "login", "logout", "setup", "own_password", "home",
    "chooser", "dcp_home", "pa_home", "pa_section",
    "pa_floor", "pa_loading", "pa_unloaded", "pa_receive", "pa_history",
    "pa_row_save", "pa_row_extra", "pa_commit", "pa_load", "set_theme", "set_language", "preparation", "loading", "return_store",
    "return_done", "delivery", "sales_orders", "sales_home", "entries", "entry", "choose",
    "pwa_manifest", "pwa_service_worker", "pwa_assetlinks",
    "chat", "chat_new", "chat_room", "chat_poll", "sales_notices_seen", "sales_notice_open",
}

# الأقسام اللي ليها مفاتيح ديناميكية (prep.<section>) مش في ROUTES
DYNAMIC = {"preparation_section"}

# «apply» مش تعديل: return_apply_* بتسجّل المرتجع (إضافة)
EDIT = ("edit", "delete", "dispose", "toggle", "password")
MIXED = {"reasons", "sacks", "production", "production_classify", "all_bags", "lists",
         "packing_batches_local", "packing_sacks_data", "packing_sacks_data_local",
         "packing_sacks_data_export", "packing_sacks_side"}  # تحتاج إضافة وتعديل معاً


def section_for(request, match):
    """مفتاح الشاشة اللي الطلب بيخصها، أو None لو الشاشة مش مسجلة."""
    name, kw = match.url_name or "", match.kwargs
    code = kw.get("plant_code")
    if code:
        screen = next((k for k, _, _ in GCC if name == k or name.startswith(k + "_")), name)
        return f"gcc.{code.upper()}.{screen}"
    if name in ("preparation", "preparation_section"):
        return f"prep.{kw['section']}" if "section" in kw else None
    if name in NOTICE:
        from dcp.models import SalesNotification
        kind = SalesNotification.objects.filter(pk=kw.get("pk")).values_list("kind", flat=True).first()
        return f"sales.{kind}" if kind else None
    if name in ROUTES:
        return ROUTES[name]
    # شبكة الأمان: أي شاشة جديدة بتاخد مفتاح تلقائي مقفول لحد ما تتفتح من فورم المستخدم
    return auto_key(name) if name else None


# شاشات إخطارات المصنع: الـview نفسه بيرفض برسالة، فالميدلوير مايقفلش قبله
PLANT_SELF_GUARDED = {"sales", "sales_new", "sales_view", "sales_edit", "sales_print",
                      "sales_list", "sales_changes_seen"}


def needed_actions(request, match):
    """العمليات المطلوبة للطلب: قراءة للـGET، وتعديل/إضافة لغير كده."""
    if request.method in ("GET", "HEAD"):
        return ["view"]
    if match.url_name in MIXED:
        return ["add", "edit"]
    if any(word in (match.url_name or "") for word in EDIT):
        return ["edit"]
    # شاشة مالهاش «إضافة» (زي المواصفة): الحفظ فيها تعديل
    acts = SCREENS.get(ROUTES.get(match.url_name), ("", "a"))[1]
    return ["add"] if "a" in acts else ["edit"]


def mapped(name):
    """هل الاسم ده متسجل؟ (لمفتاح شاشة أو كشاشة عامة)."""
    if name in OPEN or name in ROUTES or name in NOTICE or name in DYNAMIC:
        return True
    # شاشات المصانع (gcc) بتوصل بالـplant_code واسمها من قايمة GCC
    return name in {key for key, _, _ in GCC}


class PermissionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match, user = request.resolver_match, request.user
        if match is None or not user.is_authenticated:
            return None
        if match.url_name in OPEN and not kwargs.get("plant_code"):
            return None
        if kwargs.get("plant_code") and match.url_name in PLANT_SELF_GUARDED:
            return None
        section = section_for(request, match)
        needed = needed_actions(request, match)
        if not section or not all(user.can(section, a) for a in needed):
            raise PermissionDenied
        return None


def default_grants(user, plant_codes=()):
    """صلاحيات الحساب الافتراضية = اللي كان بيدخله النهاردة بالأدوار.

    بترجّع [(المفتاح، قراءة، إضافة، تعديل)]. الأعمدة الغلط بتتساب False.
    """
    boss = user.role in ("admin", "manager", "department_head")
    rows = []
    for key, (_label, acts) in SCREENS.items():
        view = write = True
        if key in ("admin.users", "admin.backup"):
            view = write = user.role == "admin"
        elif key.startswith("set.") or key in ("pack.spec", "pack.batches"):
            write = boss
        elif key == "prep.delete":
            # حذف طن من التجهيز: رئيس القسم بس
            view = write = user.role == "department_head"
        elif key == "ret.customers":
            # زي CUSTOMER_RETURN_EDIT_ROLES النهاردة — مش كل الحسابات
            write = user.role in ("shift_head", "chemist", "supervisor",
                                  "department_head", "manager", "admin")
        elif key.startswith("sales."):
            view = write = boss or bool(user.can_enter_notices)
        rows.append((key, view and "v" in acts, write and "a" in acts, write and "e" in acts))
    for code in plant_codes:
        for key, _label, acts in GCC:
            # إخطارات المصنع: القراءة والكتابة لنفس اللي كان بيدخلها النهاردة
            allowed = boss or bool(user.can_enter_notices) if key == "sales" else True
            rows.append((
                f"gcc.{code.upper()}.{key}",
                allowed and "v" in acts,
                allowed and "a" in acts,
                allowed and "e" in acts,
            ))
    return rows


def apply_grants(user, rows):
    """يحفظ الصلاحيات للحساب (update_or_create على كل مفتاح)."""
    from accounts.models import Permission
    for key, view, add, edit in rows:
        Permission.objects.update_or_create(
            user=user, section=key,
            defaults={"can_view": view, "can_add": add, "can_edit": edit},
        )


def grant_defaults(user):
    """يملا صلاحيات الحساب من أدواره ومصانعه — للـfixtures والـseed."""
    from gcc.models import Plant
    codes = [
        plant.code for plant in Plant.objects.filter(is_dcp=False, is_active=True)
        if plant.allows(user)
    ]
    apply_grants(user, default_grants(user, codes))


# --- الشاشات الجديدة: تسجيل تلقائي -------------------------------------------

AUTO_PREFIX = "auto."


def auto_key(name):
    return f"{AUTO_PREFIX}{name}"


def auto_label(name):
    """لابل مقروء من اسم الرابط: packing_shift_pdf -> «packing shift pdf»."""
    return (name or "").replace("_", " ").strip() or "شاشة"


def all_route_names():
    """كل أسماء الروابط في الـurlconf (بما فيها روابط التطبيقات الفرعية)."""
    from django.urls import get_resolver

    names = set()

    def walk(patterns):
        for pattern in patterns:
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns)
            elif pattern.name:
                names.add(pattern.name)

    walk(get_resolver().url_patterns)
    return names


def unmapped_names():
    """أسماء الروابط اللي لسه مش مسجلة في الخريطة اليدوية."""
    return sorted(name for name in all_route_names() if not mapped(name))


def auto_sections():
    """[(المفتاح، اللابل)] لكل شاشة مش متسجلة — للعرض في فورم المستخدم."""
    return [(auto_key(name), auto_label(name)) for name in unmapped_names()]


def backfill_missing_permissions():
    """يكمّل أي مفتاح جديد في الشجرة للحسابات اللي لسه مالهاش صف.

    مابيلمسش صف موجود بالقصد: الصلاحيات اللي اتظبطت من الفورم تفضل زي ما هي.
    بترجّع عدد الصفوف اللي اتضافت.
    """
    from accounts.models import Permission, User
    from gcc.models import Plant

    plants = list(Plant.objects.filter(is_dcp=False, is_active=True))
    added = 0
    for user in User.objects.filter(is_active=True):
        codes = [plant.code for plant in plants if plant.allows(user)]
        existing = set(
            Permission.objects.filter(user=user).values_list("section", flat=True)
        )
        missing = [row for row in default_grants(user, codes) if row[0] not in existing]
        if not missing:
            continue
        Permission.objects.bulk_create(
            [
                Permission(user=user, section=key, can_view=view, can_add=add, can_edit=edit)
                for key, view, add, edit in missing
            ],
            ignore_conflicts=True,
        )
        added += len(missing)
    return added


def ensure_auto_sections(names=None):
    """يعمل صلاحية مقفولة لكل شاشة جديدة، لكل حساب مفعّل. بترجّع المفاتيح اللي اتضافت.

    مقفولة بالقصد: مفيش شاشة بتتفتح لوحدها. اللي عايزها بيفتحها من فورم المستخدم.
    """
    from accounts.models import Permission, User

    backfill_missing_permissions()
    added = []
    for name in (unmapped_names() if names is None else names):
        key = auto_key(name)
        if Permission.objects.filter(section=key).exists():
            continue
        users = list(User.objects.filter(is_active=True).values_list("pk", flat=True))
        Permission.objects.bulk_create(
            [Permission(user_id=pk, section=key) for pk in users], ignore_conflicts=True,
        )
        added.append(key)
    return added


def form_groups():
    """مجموعات الشاشات لفورم المستخدم: الخريطة اليدوية + المصانع + الشاشات التلقائية."""
    groups = [
        (title, [(key, label, acts) for key, label, acts, _names in items])
        for title, items in TREE
    ]
    from gcc.models import Plant

    for plant in Plant.objects.filter(is_dcp=False, is_active=True):
        groups.append((
            plant.name_ar,
            [(f"gcc.{plant.code.upper()}.{key}", label, acts) for key, label, acts in GCC],
        ))
    auto = auto_sections()
    if auto:
        groups.append(("شاشات مش متسجلة (تلقائي)", [(key, label, "vae") for key, label in auto]))
    return groups


def granted_set(user):
    """"مفتاح:عملية" لكل صلاحية مفتوحة للحساب — للعرض في الفورم."""
    granted = set()
    if user is None:
        return granted
    for row in user.perms.all():
        for action, flag in (("view", row.can_view), ("add", row.can_add), ("edit", row.can_edit)):
            if flag:
                granted.add(f"{row.section}:{action}")
    return granted


def save_perms(request, target):
    """يحفظ اللي اتعلّم في فورم المستخدم."""
    from accounts.models import Permission

    picked = set(request.POST.getlist("perm"))
    for _title, items in form_groups():
        for key, _label, acts in items:
            Permission.objects.update_or_create(
                user=target, section=key,
                defaults={
                    f"can_{action}": action[0] in acts and f"{key}:{action}" in picked
                    for action in ("view", "add", "edit")
                },
            )
