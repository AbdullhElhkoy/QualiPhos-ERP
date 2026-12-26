"""PDF export for GCC: Arabic from right to left, one table per report."""

import io
from decimal import Decimal

import arabic_reshaper
from bidi.algorithm import get_display
from django.conf import settings
from django.utils.translation import gettext as _t
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from gcc import models

FONT = "GccAmiri"
FONT_BOLD = "GccAmiri-Bold"
_registered = False


def _register():
    global _registered
    if _registered:
        return
    fonts = settings.BASE_DIR / "static" / "fonts"
    pdfmetrics.registerFont(TTFont(FONT, str(fonts / "Amiri-Regular.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(fonts / "Amiri-Bold.ttf")))
    _registered = True


def ar(text):
    if text is None:
        return "—"
    text = str(text)
    return get_display(arabic_reshaper.reshape(text)) if text else ""


def _style(size=8.5, bold=False):
    return ParagraphStyle(
        "cell", fontName=FONT_BOLD if bold else FONT, fontSize=size,
        leading=size + 2.5, alignment=TA_CENTER, textColor=colors.HexColor("#0F172A"),
    )


def shift_pdf(plant):
    """Every shift of this plant with its bags, tons, delivered and loaded."""
    _register()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), rightMargin=10 * mm, leftMargin=10 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm, title=ar(plant.name_ar),
    )
    title = ParagraphStyle("t", fontName=FONT_BOLD, fontSize=13, leading=17,
                           alignment=TA_CENTER, textColor=colors.HexColor("#1E448D"))
    story = [Paragraph(ar(_t("تقرير الورديات") + " · " + plant.name_ar), title), Spacer(1, 6)]
    head = [ar(_t("التاريخ")), ar(_t("الوردية")), ar(_t("بجزات")), ar(_t("طن")),
            ar(_t("تسلّم للمخزن")), ar(_t("اتحمّل"))]
    rows = [[Paragraph(cell, _style(8.5, True)) for cell in head]]
    for report in models.ShiftReport.objects.all():
        delivered = sum(
            (line.bag.tons for line in models.DeliveryLine.objects.filter(
                bag__report=report, delivery__destination=models.Delivery.DESTINATION_STORE)),
            Decimal("0"),
        )
        loaded = sum(
            (line.bag.tons for line in models.LoadingLine.objects.filter(bag__report=report)),
            Decimal("0"),
        )
        rows.append([Paragraph(ar(value), _style()) for value in (
            report.date.strftime("%d/%m/%Y"), report.code, report.bags.count(),
            report.tons, delivered, loaded,
        )])
    table = Table(rows, repeatRows=1, colWidths=[30 * mm, 24 * mm, 22 * mm, 24 * mm, 34 * mm, 28 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E448D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
    ]))
    story.append(table)
    doc.build(story)
    return buffer.getvalue()
