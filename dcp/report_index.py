"""صفحة استخراج التقارير: صف لكل وردية، وأربعة أعمدة في الأول.

الترتيب من صاحب المصنع: اليوم · الوردية · QC SPECIALIST · QC Chemist، واسم
الوردية لينك بيفتح معاينة التقرير وزراري إكسل و PDF. نفس التخطيط بيتعاد على
أي نوع تقرير تاني بتغيير `columns` بس — مش بإعادة كتابة الصفحة.
"""

from django.db import models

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
    """صف لكل وردية فيها أي تحميل — كل أنواع التحميل في ملف الوردية الواحدة."""
    from dcp.models import LoadingSlip

    reports = (
        DcpReport.objects.filter(
            models.Q(export_bags_loadings__isnull=False) | models.Q(loading_slips__isnull=False)
        )
        .distinct()
        .order_by("-date", "-shift_no", "-shift_group")[:limit]
    )
    rows = []
    for report in reports:
        forms = []
        for record in report.export_bags_loadings.filter(section="bags_export"):
            forms.append("بجزات تصدير")
        for slip in report.loading_slips.all():
            forms.append(slip.get_section_display())
        designed = {"بجزات تصدير"}
        missing = sorted({name for name in forms if name not in designed})
        rows.append({
            "pk": report.pk,
            "day": report.date.strftime("%d/%m/%Y") if report.date else "",
            "shift": report.code,
            "qc_specialist": report.qc_specialist_name or "",
            "qc_chemist": report.qc_chemist_name or "",
            "forms": len(forms),
            "missing": "، ".join(missing),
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
