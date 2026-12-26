"""Excel exports for GCC. Same numbers as the screen, no extra maths."""

import io
from decimal import Decimal

from django.utils.translation import gettext as _t
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from gcc import models

HEADER_FILL = PatternFill("solid", fgColor="1E448D")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _header(ws, row, values):
    for index, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=index, value=value)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def shift_workbook(plant):
    """One sheet: every shift with its bags, tons, delivered and loaded."""
    wb = Workbook()
    ws = wb.active
    ws.title = _t("الورديات")
    _header(ws, 1, [
        _t("التاريخ"), _t("الوردية"), _t("بجزات"), _t("طن"),
        _t("تسلّم للمخزن"), _t("اتحمّل"),
    ])
    row = 2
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
        ws.cell(row=row, column=1, value=report.date.strftime("%d/%m/%Y"))
        ws.cell(row=row, column=2, value=report.code)
        ws.cell(row=row, column=3, value=report.bags.count())
        ws.cell(row=row, column=4, value=float(report.tons))
        ws.cell(row=row, column=5, value=float(delivered))
        ws.cell(row=row, column=6, value=float(loaded))
        row += 1
    for column, width in zip("ABCDEF", (12, 10, 10, 10, 14, 12)):
        ws.column_dimensions[column].width = width
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
