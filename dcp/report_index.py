"""صفحة استخراج التقارير: صف لكل وردية، وأربعة أعمدة في الأول.

الترتيب من صاحب المصنع: اليوم · الوردية · QC SPECIALIST · QC Chemist، واسم
الوردية لينك بيفتح معاينة التقرير وزراري إكسل و PDF. نفس التخطيط بيتعاد على
أي نوع تقرير تاني بتغيير `columns` بس — مش بإعادة كتابة الصفحة.
"""

from dcp.models import DcpReport, ExportBagsLoading

# تصميم كل تقرير جاي من صاحب المصنع واحد واحد؛ اللي لسه ماجاش بيبان في المعاينة
# إنه مستني، ومفيش تنزيل بيتولّد له.
DESIGNED = {
    "production-bags": False,
    "sacks-delivery-prep": False,
    "quantities": False,
    "day-analysis": False,
    "loadings": True,
    "bags-export": True,
}

EXTRACTION_COLUMNS = [
    ("day", "اليوم"),
    ("shift", "الوردية"),
    ("qc_specialist", "QC SPECIALIST"),
    ("qc_chemist", "QC Chemist"),
]


def loading_export_rows(limit=60):
    """صف لكل وردية فيها تحميل بجزات تصدير."""
    rows = []
    for record in (
        ExportBagsLoading.objects.filter(section="bags_export")
        .select_related("report")
        .order_by("-date", "-pk")[:limit]
    ):
        report = record.report if record.report_id else None
        rows.append({
            "pk": record.pk,
            "day": record.date.strftime("%d/%m/%Y") if record.date else "",
            "shift": report.shift_group if report is not None else "",
            "qc_specialist": record.qc_specialist_name or "",
            "qc_chemist": record.qc_chemist_name or "",
        })
    return rows


def shift_rows(limit=60):
    """صف لكل وردية في المصنع — للتقارير اللي بتتحسب على وردية DCP."""
    rows = []
    for report in DcpReport.objects.order_by("-date", "-shift_no", "-shift_group")[:limit]:
        rows.append({
            "pk": report.pk,
            "day": report.date.strftime("%d/%m/%Y") if report.date else "",
            "shift": report.code,
            "qc_specialist": "",
            "qc_chemist": "",
        })
    return rows


def rows_for(kind, limit=60):
    """صفوف الاستخراج لنوع تقرير."""
    if kind in ("loadings", "bags-export"):
        return loading_export_rows(limit)
    return shift_rows(limit)


def columns_for(kind):
    """أعمدة الاستخراج لنوع تقرير — كل الأنواع بتاخد نفس الأربعة دلوقتي."""
    return EXTRACTION_COLUMNS
