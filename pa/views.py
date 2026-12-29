"""شاشات مصنع حمض الفسفوريك (PA).

دلوقتي فيه الشل بس: الصفحة الرئيسية للمصنع، من غير أي جداول أو أقسام.
كل قسم جديد بياخد جدوله وشاشته هنا لما يتطلب.
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.translation import gettext as _


@login_required(login_url="dcp:login")
def home(request):
    """الصفحة الرئيسية للمصنع: الاسم، وحالة إن المصنع لسه فاضي."""
    return render(request, "pa/home.html", {
        "nav_crumbs": [(_("الرئيسية"), "/"), (_("حمض الفسفوريك"), None)],
        "nav_up": "/",
    })
