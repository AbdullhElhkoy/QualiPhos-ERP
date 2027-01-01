"""شريط التنقل: مكان الصفحة الحالية على شكل مسار بالأسماء العربية.

كل صفحة ليها اسم في القائمة، والقسم اللي بتنتمي له. الصفحة الحالية آخر
جزء في المسار (من غير لينك)، واللي قبلها أقسام بتوصل لبعضها.
"""

from django.utils.translation import gettext_lazy as _l

# شاشات GCC: مسارها «الرئيسية › كود المصنع › اسم الشاشة»، من غير طبقة أقسام.
GCC_PAGES = {
    "home": "",
    "shift": _l("الوردية"),
    "production": _l("الإنتاج"),
    "delivery": _l("التسليم"),
    "packing": _l("تعبئة الشكاير"),
    "preparation": _l("التجهيز"),
    "preparation_waste": _l("هادر المخزن"),
    "loading": _l("التحميل"),
    "returns_store": _l("مرتجع للمخزن"),
    "returns_customer": _l("مرتجع عملاء"),
    "sales_home": _l("المبيعات"),
    "sales_list": _l("إشعارات المبيعات"),
    "sales_new": _l("إشعار مبيعات جديد"),
    "sales_view": _l("إشعار مبيعات"),
    "sales_edit": _l("تعديل إشعار مبيعات"),
    "sales_print": _l("طباعة إشعار مبيعات"),
    "reports": _l("التقارير"),
    "users": _l("إدارة المستخدمين والصلاحيات"),
    "choose": _l("اختار المصنع"),
}

# اسم الرابط في urls.py → (اسم القسم, لينك القسم, اسم الصفحة)
PAGES = {
    "home": ("", "", _l("الرئيسية")),
    # رئيسية DCP بقت على /dcp/ والجزء الأخير في المسار هو كود المصنع
    "dcp_home": ("", "", "DCP"),
    # إدخال البيانات
    "entries": (_l("إدخال البيانات"), "/entry/", _l("الإدخال")),
    "all_bags": (_l("إدخال البيانات"), "/entry/", _l("كل البجزات")),
    "production": (_l("إدخال البيانات"), "/entry/", _l("إنتاج البجزات")),
    "church_production": (_l("إدخال البيانات"), "/entry/", _l("بجزات الكنسه والصناعى")),
    "church_production_new": (_l("بجزات الكنسه والصناعى"), "/entry/church-production/", _l("إنتاج بجزات الكنسه")),
    "church_industrial_conversion": (_l("بجزات الكنسه والصناعى"), "/entry/church-production/", _l("تدوير بجزات الكنسة فى صناعى")),
    "church_industrial_issue": (_l("بجزات الكنسه والصناعى"), "/entry/church-production/", _l("تسليم البجزات الصناعى للمخزن")),
    "church_acid_issue": (_l("بجزات الكنسه والصناعى"), "/entry/church-production/", _l("صرف البجزات لمصنع حمض الفسفوريك")),
    "production_classify": (_l("إدخال البيانات"), "/entry/production/", _l("بجزات الوردية")),
    "loading": (_l("إدخال البيانات"), "/entry/", _l("التحميل")),
    "loading_bags_export": (_l("إدخال البيانات"), "/entry/loading/", _l("تحميل بجزات تصدير")),
    "loading_sacks_export": (_l("التحميل"), "/entry/loading/", _l("شكاير تصدير")),
    "loading_sacks_local": (_l("التحميل"), "/entry/loading/", _l("شكاير محلي")),
    "loading_bags_local": (_l("التحميل"), "/entry/loading/", _l("بجزات محلي")),
    "loading_bulk": (_l("التحميل"), "/entry/loading/", _l("بالك تصدير")),
    "preparation": (_l("إدخال البيانات"), "/entry/", _l("التجهيز")),
    "preparation_waste": (_l("إدخال البيانات"), "/entry/", _l("هادر المخزن")),
    "store_warehouse": ("", "", _l("الأرصدة والمخزون")),
    "stock_section": (_l("الأرصدة والمخزون"), "/entry/warehouse/", ""),
    "export_orders": (_l("الأرصدة والمخزون"), "/entry/warehouse/", _l("متابعة طلبيات التصدير")),
    "export_orders_state": (_l("الأرصدة والمخزون"), "/entry/warehouse/", _l("متابعة طلبيات التصدير")),
    "export_order_detail": (_l("الأرصدة والمخزون"), "/entry/warehouse/", _l("متابعة طلبيات التصدير")),
    "stock_detail": (_l("الأرصدة والمخزون"), "/entry/warehouse/", _l("تفصيل")),
    "delivery": (_l("إدخال البيانات"), "/entry/", _l("التسليم")),
    "delivery_bags": (_l("إدخال البيانات"), "/entry/delivery/", _l("تسليم البجزات")),
    "delivery_bags_edit": (_l("إدخال البيانات"), "/entry/delivery/bags/", _l("تعديل تسليم البجزات")),
    "delivery_bags_done": (_l("إدخال البيانات"), "/entry/delivery/bags/", _l("تم تسليم البجزات")),
    "delivery_sacks": (_l("إدخال البيانات"), "/entry/delivery/", _l("تسليم الشكاير")),
    "delivery_sacks_edit": (_l("إدخال البيانات"), "/entry/delivery/sacks/", _l("تعديل تسليم الشكاير")),
    "delivery_sacks_done": (_l("إدخال البيانات"), "/entry/delivery/sacks/", _l("تم تسليم الشكاير")),
    "sacks": (_l("إدخال البيانات"), "/entry/", _l("تعبئة الشكاير")),
    "return_store": (_l("إدخال البيانات"), "/entry/", _l("مرتجع للمخزن")),
    "return_store_bags": (_l("إدخال البيانات"), "/entry/return-store/", _l("مرتجع بجزات")),
    "return_store_sacks": (_l("إدخال البيانات"), "/entry/return-store/", _l("مرتجع شكاير")),
    "return_customers": (_l("إدخال البيانات"), "/entry/", _l("مرتجع عملاء")),
    # البيانات المسجلة
    "records": (_l("البيانات المسجلة"), "", _l("البيانات المسجلة")),
    "backup_page": (_l("الإدارة"), "", _l("نسخة احتياطية")),
    "search": ("", "", _l("البحث")),
    "records_section": (_l("البيانات المسجلة"), "/records/", _l("قسم")),
    "records_loading": (_l("البيانات المسجلة"), "/records/", _l("التحميل")),
    # التقارير
    "reports": (_l("التقارير"), "", _l("التقارير")),
    "reports_section": (_l("التقارير"), "/reports/", _l("قسم")),
    # تعبئة الشكاير
    "packing_classify": (_l("تعبئة الشكاير"), "", _l("بيانات الوردية")),
    "packing_shift": (_l("تعبئة الشكاير"), "/packing/classify/", _l("بيانات الوردية")),
    "packing_sacks_data": (_l("تعبئة الشكاير"), "/packing/classify/", _l("بيانات الشكاير")),
    "packing_sacks_data_local": (_l("تعبئة الشكاير"), "/packing/classify/", _l("بيانات شكاير محلي")),
    "packing_sacks_side": (_l("تعبئة الشكاير"), "/packing/classify/", _l("تغيير نوع الطن")),
    "packing_sacks_data_export": (_l("تعبئة الشكاير"), "/packing/classify/", _l("بيانات شكاير تصدير")),
    "packing_spec": (_l("تعبئة الشكاير"), "/packing/classify/", _l("مواصفة التعبئة")),
    "packing_batches": (_l("تعبئة الشكاير"), "/packing/classify/", _l("باتشات الشكائر")),
    "packing_batches_local": (_l("تعبئة الشكاير"), "/packing/classify/", _l("Sack batches · DOM")),
    "packing_batches_export": (_l("تعبئة الشكاير"), "/packing/classify/", _l("Sack batches · EXP")),
    # المبيعات والقوائم
    "sales_home": (_l("المبيعات"), "", _l("المبيعات")),
    "sales_orders": (_l("المبيعات"), "", _l("المبيعات")),
    "sales_export": (_l("المبيعات"), "/sales/", _l("تصدير")),
    "sales_local": (_l("المبيعات"), "/sales/", _l("محلي")),
    "lists_view": (_l("القوائم"), "", _l("القوائم")),
    # الإعدادات
    "limits": (_l("الإعدادات"), "", _l("الحدود")),
    "spec": (_l("الإعدادات"), "", _l("المواصفات")),
    "spec_bags": (_l("الإعدادات"), "/spec/", _l("مواصفات البجزات")),
    "reasons": (_l("الإعدادات"), "", _l("الأسباب")),
    "analysis_items": (_l("الإعدادات"), "", _l("عناصر التحليل")),
    "ton_story": (_l("التقارير"), "", _l("قصة الطن")),
    "cnumber_settings": (_l("الإعدادات"), "", _l("رقم C")),
    # عام
    "chat": ("", "", _l("الشات")),
    "activity_feed": ("", "", _l("سجل النشاط")),
    "listing": (_l("البيانات المسجلة"), "", _l("البيانات التفصيلية")),
    "own_password": ("", "", _l("كلمة السر")),
}


PREP_SECTION_NAMES = {
    "bags_export": _l("بجزات تصدير"),
    "sacks_export": _l("شكاير تصدير"),
    "sacks_local": _l("شكاير محلي"),
}


SECTION_NAMES = {
    "loading": _l("التحميل"),
    "preparation": _l("التجهيز"),
    "delivery": _l("التسليم"),
    "sacks": _l("الشكاير"),
    "bags": _l("البجزات"),
    "production": _l("الإنتاج"),
    "warehouse": _l("المخزن"),
}


def _plant_for(match):
    """المصنع اللي إحنا جوّاه من الـnamespace، أو None لو إحنا بره المصانع.

    شاشات DCP كلها في namespace اسمه dcp، وشاشات GCC في gcc ومعاها كود المصنع.
    """
    ns = getattr(match, "namespace", "") or ""
    if ns not in ("dcp", "gcc"):
        return None
    from portal import plants as registry  # مستورد هنا عشان مايبقاش import دائري

    if ns == "dcp":
        return registry.DCP
    return registry.get((match.kwargs or {}).get("plant_code", ""))


STOCK_SECTION_NAMES = {
    "floor-bags": _l("أرضية الإنتاج — بجزات"),
    "floor-sacks": _l("أرضية الإنتاج — شكاير"),
    "floor-kansa": _l("أرضية الإنتاج — كنسة"),
    "floor-industrial": _l("بجزات الصناعى"),
    "industrial-floor": _l("أرضية الإنتاج"),
    "industrial-store": _l("رصيد المخزن"),
    "store-bags": _l("المخزن — بجزات"),
    "store-sacks": _l("المخزن — شكاير"),
    "balances": _l("أرصدة المخزن"),
    "entries": _l("اللي دخل المخزن"),
    "exits": _l("اللي خرج من المخزن"),
    "local": _l("تحميلات المحلى"),
}


def crumbs(request):
    """مسار الصفحة: من الجذر لحد الصفحة الحالية، وجوّه المصنع اسمه بعد الرئيسية."""
    match = getattr(request, "resolver_match", None)
    if match is None or not getattr(request.user, "is_authenticated", False):
        return []

    name = match.url_name or ""
    info = PAGES.get(name)
    if name in ("stock_section", "stock_detail"):
        section = (match.kwargs or {}).get("section", "")
        info = (info[0], info[1], STOCK_SECTION_NAMES.get(section, _l("قسم")))
    # أقسام التجهيز (/entry/preparation/<section>/) — الاسم من اللينك مش من الـslug
    if name == "preparation_section":
        slug = (match.kwargs or {}).get("section", "")
        info = (_l("إدخال البيانات"), "/entry/", PREP_SECTION_NAMES.get(slug, _l("قسم")))

    # الأقسام اللي بتتفتح من نفس الصفحة (/records/<section>/): اسم القسم من اللينك
    if info and info[2] == "قسم":
        slug = (match.kwargs or {}).get("section", "")
        info = (info[0], info[1], SECTION_NAMES.get(slug, slug or _l("قسم")))
    # أول جزء في المسار هو البوابة، وكل شاشات المصنع بتبدأ منها
    trail = [(_l("الرئيسية"), "/")]

    plant = _plant_for(match)
    if plant is not None:
        trail.append((plant.code, plant.url))
        if getattr(match, "namespace", "") == "gcc":
            page = GCC_PAGES.get(name, "")
            if page:
                trail.append((page, None))
            else:
                # شاشة المصنع الرئيسية: كود المصنع نفسه هو آخر جزء
                trail[-1] = (plant.code, None)
            return trail
        # DCP: الشاشة الرئيسية اسمها DCP أصلاً، فمفيش تكرار للاسم
        if info and info[2] == plant.code:
            trail[-1] = (plant.code, None)
            return trail

    if info:
        section, section_url, page = info
        if section:
            # القسم بيتحط لو احنا مش واقفين عليه بالظبط
            if section_url and section_url != request.path:
                trail.append((section, section_url))
            else:
                trail.append((section, None))
        if page and page != section:
            trail.append((page, None))
        elif page and not section:
            trail.append((page, None))
    else:
        # صفحة مش في القائمة: بنعرض آخر جزء من اللينك
        last = [p for p in request.path.split("/") if p]
        trail.append((last[-1] if last else _l("الصفحة"), None))

    # آخر جزء هو الصفحة الحالية: من غير لينك
    return [(label, None if i == len(trail) - 1 else url) for i, (label, url) in enumerate(trail)]


def title(request):
    """عنوان قصير للتاب: آخر جزء في المسار."""
    trail = crumbs(request)
    return trail[-1][0] if trail else ""


def up_url(request):
    """لينك «لأعلى مستوى»: أقرب جزء قبله لينك."""
    trail = crumbs(request)
    for label, url in reversed(trail[:-1]):
        if url:
            return url
    return "/"
