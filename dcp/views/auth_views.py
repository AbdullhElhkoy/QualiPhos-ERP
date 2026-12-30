"""auth_views: الدخول والخروج، مع عدّاد محاولات وقفل بيفتح لوحده."""

from math import ceil

from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from auditlog import services as security
from auditlog.models import AuditEvent


def _safe_next(request, default="dcp:home"):
    """الوجهة بعد الدخول: من الطلب لو هي على نفس الموقع، وإلا الرئيسية.

    قبل كده كان `?next=` بيتنفذ زي ما هو، فأي لينك يبدأ بدوميننا ويودّي على
    موقع تاني بعد الدخول — تصيّد واضح.
    """
    target = request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return reverse(default)


def dcp_login(request):
    if request.user.is_authenticated:
        return redirect("dcp:home")

    from accounts.views import _needs_setup

    if _needs_setup():
        return redirect("accounts:setup")

    error = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        key = security.login_key(request, username)
        wait = security.locked_for(key)
        if wait:
            # القفل ساكت وبيفتح لوحده: مش محتاج حد يفتحه للأدمن.
            response = render(
                request, "dcp/429.html",
                {"minutes": max(1, ceil(wait / 60)), "retry_after": wait},
                status=429,
            )
            response["Retry-After"] = str(wait)
            return response
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None:
            security.register_failure(request, key, username)
            error = "الاسم أو كلمة السر غلط."
        else:
            security.clear_failures(key)
            login(request, user)
            security.record(request, AuditEvent.KIND_LOGIN, f"دخول: {user.username}")
            return redirect(_safe_next(request))
    return render(request, "dcp/login.html", {
        "error": error,
        "expired": request.GET.get("expired") == "1",
    })



def dcp_logout(request):
    """الخروج.

    الرابط في الشريط لينك عادي (GET) عشان يشتغل من غير جافاسكريبت، فبنمنع
    الطلبات اللي جاية من موقع تاني: أي صفحة برّه تقدر تطفي جلسة المستخدم بـ
    <img src="/logout/">. المتصفحات الحديثة بتبعت Sec-Fetch-Site، وبنرفض
    cross-site بيه، وبنرجع للـReferer لو موجود.
    """
    fetch_site = (request.headers.get("Sec-Fetch-Site") or "").lower()
    if fetch_site and fetch_site not in ("same-origin", "none"):
        return render(request, "dcp/403.html", {"reason": ""}, status=403)
    referer = request.headers.get("Referer") or ""
    if referer and not url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return render(request, "dcp/403.html", {"reason": ""}, status=403)
    logout(request)
    return redirect("dcp:login")
