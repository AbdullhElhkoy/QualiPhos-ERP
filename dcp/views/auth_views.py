"""auth_views: moved verbatim out of dcp/views.py."""

from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render


def dcp_login(request):
    if request.user.is_authenticated:
        return redirect("dcp:home")

    from accounts.views import _has_manager

    if not _has_manager():
        return redirect("accounts:setup")
    error = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None:
            error = "الاسم أو كلمة السر غلط."
        else:
            login(request, user)
            return redirect(request.GET.get("next") or "dcp:home")
    return render(request, "dcp/login.html", {
        "error": error,
        "expired": request.GET.get("expired") == "1",
    })



def dcp_logout(request):
    logout(request)
    return redirect("dcp:login")

