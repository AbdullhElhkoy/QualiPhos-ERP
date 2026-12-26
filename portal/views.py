"""بوابة المصانع: صفحة الجذر اللي بيفتح عليها الموقع."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from portal import plants


@login_required(login_url="dcp:login")
def chooser(request):
    """الرئيسية: بانر الموقع، وكارت لكل مصنع، وكارت إدارة المستخدمين."""
    lang = "en" if str(getattr(request, "LANGUAGE_CODE", "ar")).startswith("en") else "ar"
    cards = []
    for entry in plants.cards(request.user):
        is_plant = entry.kind in ("dcp", "gcc")
        cards.append({
            "url": entry.url,
            "title": entry.code if is_plant else entry.name(lang),
            "sub": entry.name(lang) if is_plant else entry.hint(lang),
            "kind": entry.kind,
        })
    # الثيم: التصميم بيتبع الجهاز، واختيار المستخدم "ليلي" في التطبيق بيغلب.
    chosen = getattr(request.user, "theme", "") or ""
    return render(request, "portal/chooser.html", {
        "cards": cards,
        "today": timezone.localdate(),
        "theme_choice": "dark" if chosen == "dark" else "",
    })
