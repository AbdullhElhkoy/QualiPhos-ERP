"""قراءة قواعد التصنيف السارية. من غير صف محفوظ بتتطبق القيم الأصلية."""
import operator
from decimal import Decimal

OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
OP_LABELS = {">": "أكبر من", ">=": "من أول", "<": "أقل من", "<=": "لحد"}
RESULTS = [("R", "R"), ("W", "W"), ("B", "B"), ("GY", "G+Y"), ("GH", "G أو Y حسب الارتفاع")]
DEFAULT_ROWS = [
    ["MC", ">", "4", "R"], ["MC", ">", "3", "W"],
    ["P2O5", "<", "39", "R"], ["P2O5", "<=", "40.5", "W"], ["P2O5", ">", "40.5", "GH"],
    ["CA", ">", "27", "B"], ["CA", "<", "26", "GY"],
    ["CL", ">", "1", "R"],
    ["F", ">", "1800", "R"], ["F", ">=", "1600", "W"],
]


def for_date(day):
    """(الصفوف، حد الارتفاع، قاعدة Ca+F) السارية في التاريخ ده.

    من غير أي نسخة سارية قبل التاريخ ده، القيم الأصلية هي اللي بتشتغل.
    """
    from dcp.models import ClassRules
    if day is not None:
        saved = (
            ClassRules.objects.filter(effective_from__lte=day)
            .order_by("-effective_from", "-pk")
            .first()
        )
    else:
        saved = ClassRules.objects.order_by("-effective_from", "-pk").first()
    if saved is None:
        return DEFAULT_ROWS, Decimal("105"), True
    return saved.rows, saved.height_limit, saved.ca_f_is_red


def current():
    """قواعد النهارده — للشاشات الحية."""
    from django.utils import timezone

    return for_date(timezone.localdate())
