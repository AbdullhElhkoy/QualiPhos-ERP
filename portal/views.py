"""بوابة المصانع: صفحة الجذر اللي بيفتح عليها الموقع."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from portal import plants


@login_required(login_url="dcp:login")
def chooser(request):
    """الرئيسية: بانر الموقع، وكارت لكل مصنع، وكارت المستخدمين."""
    lang = "en" if str(getattr(request, "LANGUAGE_CODE", "ar")).startswith("en") else "ar"
    cards = []
    for entry in plants.cards(request.user):
        full = entry.name(lang)
        is_plant = entry.kind in ("dcp", "gcc")
        cards.append({
            "url": entry.url,
            "title": entry.code if is_plant else full,
            "sub": full if is_plant else "",
            "kind": entry.kind,
        })
    return render(request, "portal/chooser.html", {
        "cards": cards,
        "today": timezone.localdate(),
    })
