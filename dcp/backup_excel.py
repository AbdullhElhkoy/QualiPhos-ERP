"""باك أب إكسل: كل ملفات الإكسل اللي بتنزل لوحدها، في ZIP واحد.

مفيش كود تصدير جديد هنا: كل ملف بيتعمل بنفس الدالة اللي بتعمله وهو بينزل
من شاشته، بس بفلتر «كل التواريخ» للملفات اللي بتتأثر بفلتر الشاشة.
"""

from io import BytesIO
import zipfile

from django.http import HttpRequest, QueryDict
from django.utils import timezone


class BackupExportFailed(Exception):
    """ملف من ملفات الإكسل وقع — الباك أب كله بيقف، ومفيش تنزيل ناقص."""

    def __init__(self, name, detail):
        self.name = name
        self.detail = detail
        super().__init__(f"{name}: {detail}")


# جداول الأرصدة اللي ليها تصدير إكسل (زي /stock/export/<table>/xlsx)
STOCK_TABLES = (
    "floor-bags", "store-bags", "floor-sacks", "store-sacks", "floor-kansa",
    "floor-industrial", "floor-industrial-issues", "entries", "exits",
    "balances", "local", "orders", "order-detail",
)

# أقسام البيانات المسجلة اللي ليها تصدير إكسل (زي /records/<section>/export.xlsx)
RECORD_SECTIONS = (
    "production", "sacks", "delivery", "return-store", "return-customers",
    "preparation",
)

# أقسام التحميل اللي ليها بيانات مسجلة (بجزات صناعى مش منها: مفيش جدول ليه)
LOADING_SECTIONS = (
    "bags-export", "sacks-export", "bulk-export", "bags-local", "sacks-local",
)


def _request(user, query=""):
    """طلب وهمي بنفس الشكل اللي دوال التصدير بتقرا منه، عشان نستخدمها زي ما هي."""
    request = HttpRequest()
    request.method = "GET"
    request.GET = QueryDict(query)
    request.user = user
    return request


def _all_dates_query():
    """فلتر «كل التواريخ» للبيانات المسجلة — مش بيتأثر بفلتر الشاشة."""
    today = timezone.localdate()
    return f"view=range&range=1&from=1900-01-01&to={today.isoformat()}"


def files(user):
    """[(اسم الملف, دالة بترجّع محتواه)] بترتيب ثابت."""
    from dcp import loading_exports
    from dcp.views import (
        church_views, listing_views, packing_views, production_views, records_views,
    )

    plain = _request(user)
    ranged = _request(user, _all_dates_query())
    out = [
        ("all-bags.xlsx", lambda: production_views.all_bags_export(plain).content),
        ("packing-shift.xlsx", lambda: packing_views.packing_shift_xlsx(plain).content),
        ("packing-sacks.xlsx", lambda: packing_views.packing_sacks_xlsx(plain).content),
        ("listing.xlsx", lambda: listing_views.listing_xlsx(plain).content),
    ]
    for table in STOCK_TABLES:
        out.append((
            f"stock-{table}.xlsx",
            lambda table=table: church_views.stock_export(plain, table, "xlsx").content,
        ))
    for section in RECORD_SECTIONS:
        out.append((
            f"records-{section}.xlsx",
            lambda section=section: records_views.records_section_xlsx(ranged, section).content,
        ))
    for section in LOADING_SECTIONS:
        out.append((
            f"loading-{section}.xlsx",
            lambda section=section: loading_exports.workbook(section),
        ))
    return out


def build_zip(user):
    """ZIP فيه كل الملفات.

    بيجهّز كل الملفات في الذاكرة الأول، وبعدين يكتب الـZIP — فلو أي ملف وقع،
    الاستثناء بيطلع باسمه ومفيش ZIP ناقص بيتسلّم.
    """
    payloads = []
    for name, build in files(user):
        try:
            content = build()
        except BackupExportFailed:
            raise
        except Exception as exc:  # بنسمّي الملف اللي وقع بدل ما نبلع الغلط
            raise BackupExportFailed(name, str(exc) or exc.__class__.__name__) from exc
        if not content:
            raise BackupExportFailed(name, "الملف طلع فاضي")
        payloads.append((name, content))

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in payloads:
            archive.writestr(name, content)
    return buffer.getvalue()
