"""بوابة المصانع: صفحة الجذر اللي بيفتح عليها الموقع."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse

from portal import plants


@login_required(login_url="dcp:login")
def chooser(request):
    """الرئيسية: كارت لكل مصنع، وكارت المستخدمين."""
    lang = "en" if str(getattr(request, "LANGUAGE_CODE", "ar")).startswith("en") else "ar"
    cards = [
        {"url": entry.url, "name": entry.name(lang), "is_dcp": entry.is_dcp, "code": entry.code}
        for entry in plants.entries(request.user)
    ]
    return render(request, "portal/chooser.html", {
        "cards": cards,
        "users_url": reverse("gcc:users"),
    })
