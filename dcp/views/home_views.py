"""home_views: moved verbatim out of dcp/views.py."""

from collections import defaultdict
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from accounts.models import User
from django.http import JsonResponse
from django.utils.translation import gettext as _t
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from dcp import rotation, testdata
from dcp.models import CNumberSettings, CLASS_LABELS, PROPERTY_CODES, Bag, DcpReport, Reason, SpecLimit
from .common_views import can_manage


@login_required(login_url="dcp:login")
def home(request):
    current_shift = rotation.shift_at(timezone.now())
    today = timezone.localdate()
    month_start = today.replace(day=1)

    reports_today = DcpReport.objects.filter(date=today)
    bags_today = Bag.objects.filter(report__date=today)
    bags_month = Bag.objects.filter(report__date__gte=month_start)

    total_today = bags_today.count()
    conforming_today = sum(1 for b in bags_today if b.is_conforming)

    by_class = defaultdict(int)
    for bag in bags_month:
        if bag.classification:
            by_class[bag.classification] += 1

    recent = DcpReport.objects.select_related("created_by").order_by("-date", "-shift_no")[:8]

    limits_missing = [code for code in PROPERTY_CODES if SpecLimit.for_date(code, today) is None]

    context = {
        "today": today,
        "reports_today": reports_today,
        "tons_today": total_today,
        "tons_month": bags_month.count(),
        "conformance_today": (conforming_today / total_today) if total_today else None,
        "by_class": [(code, CLASS_LABELS[code], by_class.get(code, 0)) for code, _l in
                     [("G", ""), ("Y", ""), ("GY", ""), ("B", ""), ("W", ""), ("R", "")]],
        "recent": recent,
        "limits_missing": limits_missing,
        "can_manage": can_manage(request.user),
        "open_limits": SpecLimit.objects.count() == 0,
        "current_shift": current_shift,
        "listing_bags": Bag.objects.count(),
        "user_count": User.objects.filter(is_active=True).count(),
        "reasons_count": Reason.objects.filter(is_active=True).count(),
        "c_number_code": CNumberSettings.load().code,
        "theme": _theme(request),
    }
    return render(request, "dcp/home.html", context)



@login_required(login_url="dcp:login")
def set_theme(request):
    """تبديل الثيم (نهاري/ليلي) — بيتحفظ على المستخدم عشان يفضل معاه."""
    theme = (request.POST.get("theme") or "").strip()
    if theme not in ("light", "dark"):
        theme = "dark" if getattr(request.user, "theme", "light") == "light" else "light"
    request.user.theme = theme
    request.user.save(update_fields=["theme"])
    request.session["theme"] = theme
    if request.headers.get("x-requested-with") == "fetch" or request.content_type == "application/json":
        return JsonResponse({"theme": theme})
    nxt = request.POST.get("next") or reverse("dcp:home")
    return redirect(nxt)



def _theme(request):
    """الثيم الحالي: اللي المستخدم اختاره، وإلا نهاري."""
    if not request.user.is_authenticated:
        return "light"
    theme = getattr(request.user, "theme", "") or "light"
    return theme if theme in ("light", "dark") else "light"



@login_required(login_url="dcp:login")
def entries_page(request):
    """شاشة إدخال البيانات — الخمس شاشات جوه التابعة، مش على الرئيسية."""
    return render(request, "dcp/entries.html", {"current_shift": rotation.shift_at(timezone.now())})



ENTRY_SCREENS = {
    "loading": {
        "name": "إدخال بيانات التحميل",
        "name_en": "Loading entry",
        "hint": "أرقام البجزات والشكاير اللي بتتحمّل، وبيانات الشحنة والعميل والدولة.",
        "notes": [
            "بيتغذّى منه نموذج التحميل EV-QC-P-10-F-08.",
            "بياخد أرقام كل حاجة: البجزات والشكاير.",
            "بيرفض رقم مش متجهّز، أو متحمّل قبل كده، أو من تصنيف تاني.",
        ],
    },
    "preparation": {
        "name": "التجهيز",
        "name_en": "Preparation",
        "hint": "الشكاير المتجهزة لكل باتش، والمتجهّز مقابل المسلَّم.",
        "notes": [
            "بيغذّي سؤال المتجهّز مقابل المسلَّم والفارق اللي في النص.",
            "محتاج تحديد: الشكارة بتتجهز إمتى، وبأي رقم، وبتربط بأي باتش.",
        ],
    },
    "return_store": {
        "name": "مرتجع من المخزن",
        "name_en": "Return from warehouse",
        "hint": "رجوع بجزات من المخزن — الشكل والحقول لسه بتتحدد.",
        "notes": [
            "الحقول والحركة لسه مش محددة، والشاشة دي مكان فاضي مقصود.",
            "اللي مطلوب فيها هيتحدد بعدين، ومش هيتخترع من نفسه.",
        ],
    },
    "return_customers": {
        "name": "مرتجع من العملاء",
        "name_en": "Return from customers",
        "hint": "رجوع من العملاء — الشكل والحقول لسه بتتحدد.",
        "notes": [
            "الحقول والحركة لسه مش محددة، والشاشة دي مكان فاضي مقصود.",
            "اللي مطلوب فيها هيتحدد بعدين، ومش هيتخترع من نفسه.",
        ],
    },
    "production": {
        "name": "الإنتاج",
        "name_en": "Production",
        "hint": "تقرير مصنع DCP — C-1-10.",
        "notes": [],
    },
    "delivery": {
        "name": "التسليم",
        "name_en": "Delivery",
        "hint": "البجزات المسلَّمة للمخزن، لكل تصنيف وباتش ووردية.",
        "notes": [
            "بيغذّي المسلَّم في ميزان المواد.",
            "محتاج تحديد: التسليم بيتسجل بالبجزة ولا بالشكارة، ومين بيستلم.",
        ],
    },
    "sacks": {
        "name": "الشكاير",
        "name_en": "Sacks",
        "hint": "الشكاير المنتجة والمتعبة والمحمّلة، وعددها لكل باتش وتصنيف.",
        "notes": [
            "بيغذّي أسئلة الشكاير: لكل باتش، ولكل تصنيف، وفي الوردية.",
            "محتاج تحديد: وزن الشكارة، ورقمها، وربطها بالبجزة.",
        ],
    },
}



@login_required(login_url="dcp:login")
def entry_screen(request, slug):
    """شاشات الإدخال: الإنتاج شغال، والباقي بيقول بصراحة إنه لسه ما اتبناش."""
    if slug == "production":
        return redirect("dcp:reports")
    if slug == "return_customers":
        return redirect("dcp:return_customers")
    screen = ENTRY_SCREENS.get(slug)
    if screen is None:
        messages.error(request, _t("الشاشة دي مش موجودة."))
        return redirect("dcp:home")
    return render(request, "dcp/entry_not_built.html", {
        "entry_name": screen["name"],
        "entry_hint": screen["hint"],
        "entry_notes": screen["notes"],
    })



@login_required(login_url="dcp:login")
def test_data(request):
    """زرع ومسح بيانات إنتاج تجريبية — لرئيس القسم أو المدير بس."""
    if not can_manage(request.user):
        messages.error(request, _t("بيانات الاختبار لرئيس القسم أو المدير."))
        return redirect("dcp:home")

    result = None
    if request.method == "POST":
        action = request.POST.get("action") or ""
        if action == "seed":
            result = testdata.seed(request.user)
            if result.get("seeded"):
                messages.success(
                    request,
                    _t("بيانات الاختبار اتزرعت: {reports} وردية، {groups} عينة، {bags} بجزة.").format(
                        reports=result["reports"], groups=result["groups"], bags=result["bags"],
                    ),
                )
            else:
                messages.info(request, result.get("message") or _t("مفيش تغيير."))
        elif action == "clear":
            result = testdata.clear()
            messages.success(
                request,
                _t("بيانات الاختبار اتمسحت: {bags} بجزة و{groups} عينة و{reports} وردية.").format(
                    bags=result["bags"], groups=result["groups"], reports=result["reports"],
                ),
            )
        return redirect("dcp:test_data")

    return render(request, "dcp/test_data.html", {
        "state": testdata.summary(),
        "marker": testdata.MARKER,
        "test_date": testdata.TEST_DATE,
        "bags_per_shift": testdata.BAGS_PER_SHIFT,
        "group_size": testdata.GROUP_SIZE,
    })

