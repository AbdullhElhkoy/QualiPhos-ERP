"""شاشات مصنع حمض الفسفوريك (PA).

دلوقتي: الصفحة الرئيسية بكروت الأقسام، وصفحة لكل قسم فيها مربعين التركيز
(61.5% و43%) فاضيين. مفيش جداول ولا حفظ — البنية بس.
"""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils.translation import gettext as _

from pa import sections as pa_sections


def _crumbs(*extra):
    crumbs = [(_("الرئيسية"), "/"), (_("حمض الفسفوريك"), "/pa/")]
    crumbs.extend(extra)
    return crumbs


@login_required(login_url="dcp:login")
def home(request):
    """الصفحة الرئيسية للمصنع: كروت الأقسام الأربعة."""
    return render(request, "pa/home.html", {
        "sections": pa_sections.SECTIONS,
        "nav_crumbs": [(_("الرئيسية"), "/"), (_("حمض الفسفوريك"), None)],
        "nav_up": "/",
    })


@login_required(login_url="dcp:login")
def section(request, section):
    """صفحة قسم: عنوانه، ومربعين فاضيين للتركيزين."""
    found = pa_sections.get(section)
    if found is None:
        raise Http404("القسم مش موجود.")
    return render(request, "pa/section.html", {
        "section": found,
        "grades": pa_sections.GRADES if found["tiles"] else (),
        "nav_crumbs": _crumbs((found["name_ar"], None)),
        "nav_up": "/pa/",
    })
