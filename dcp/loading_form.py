"""ورقة تحميل البجزات (Loading Report) — بنفس شكل الفورم اللي في اليد.

الفورم EV-QC-P-10-F-08: رأس فيه اللوجو، عنوان، سطر التاريخ والوردية، جدول
أحد عشر عمود، أرقام البجزات خمسة في السطر لكل حاوية، Gross WT واحد للبلوك،
وسطرين توقيع، وشريط الكود في الآخر.

الأرقام اللي على الورقة كلها من السجلات: الورقة من `ExportBagsLoading`،
الحاويات من `ExportBagsContainer`، وأرقام البجزات من التجهيز (`Preparation`)
بتتقسم على الحاويات بالترتيب — ٢٥ رقم للحاوية، ٥ في السطر.
"""

import io
from decimal import Decimal

from django.utils import timezone

from dcp import pdf as base_pdf

FORM_CODE = "EV-QC-P-10-F-08"
FORM_PAGE = "page 1 of 1"
FORM_AMEND_DATE = "01/12/2026"
FORM_ISSUE_DATE = "10/06/2018"
FORM_ISSUE_NO = "2/2"

NUMBERS_PER_LINE = 5
LINES_PER_CONTAINER = 5
BAGS_PER_CONTAINER = NUMBERS_PER_LINE * LINES_PER_CONTAINER
BLANK_BLOCKS = 2


def _num(value, digits=2):
    """رقم الورقة: من غير أصفار زيادة، و«0» لو فاضي."""
    if value is None:
        return "0"
    text = f"{Decimal(value):.{digits}f}"
    return text.rstrip("0").rstrip(".") or "0"


def _chunks(numbers):
    """أرقام البجزة: خمسة في السطر، خمسة سطور للحاوية، والناقص خانات فاضية."""
    numbers = [str(number) for number in numbers]
    lines = []
    for start in range(0, len(numbers), NUMBERS_PER_LINE):
        line = numbers[start:start + NUMBERS_PER_LINE]
        lines.append(line + [""] * (NUMBERS_PER_LINE - len(line)))
    while len(lines) < LINES_PER_CONTAINER:
        lines.append([""] * NUMBERS_PER_LINE)
    return lines


def bag_numbers_for_slip(slip):
    """أرقام البجزات على الورقة: اللي متسجلة على كل حاوية، وإلا المتجهّز على الدفعة."""
    numbers = []
    for line in slip.containers.all():
        numbers.extend(line.numbers)
    if numbers:
        return numbers
    from dcp.models import Preparation

    if slip.instalment_id is None:
        return []
    prepared = (
        Preparation.objects.filter(section="bags_export", instalment_id=slip.instalment_id)
        .select_related("bag")
        .order_by("bag__number", "pk")
    )
    return [prep.bag.number for prep in prepared if prep.bag_id]


def qc_names(slip):
    """أسماء الـQC: من سجل تحميل البجزات بتاع نفس الدفعة، وإلا فاضية."""
    from dcp.models import ExportBagsLoading

    record = None
    if slip.instalment_id is not None:
        record = (
            ExportBagsLoading.objects.filter(section="bags_export", instalment_id=slip.instalment_id)
            .order_by("-pk")
            .first()
        )
    if record is None:
        return "", ""
    return record.qc_specialist_name or "", record.qc_chemist_name or ""


def form_data(slip, numbers=None):
    """بيانات الورقة كاملة، جاهزة للعرض أو للطبع — من قائمة التحميل (LoadingSlip).

    كل حاوية بأرقامها هي (اللي اتوزّعت عليها بالوزن وقت الحفظ)، من غير تقسيم
    ثابت. لو الوردية أكبر من صفحة، الورقة بتقول كده صريح بدل ما تصغّر الخط.
    """
    containers = list(slip.containers.all())

    blocks = []
    for container in containers:
        container_numbers = container.numbers
        blocks.append({
            "container_no": container.container_no or "",
            "container_no_2": "",
            "net_wt": _num(slip.net_wt),
            "lines": _chunks(container_numbers),
            "numbers": container_numbers,
        })

    # سعة الصفحة: خمس بلوكات × خمسة سطور
    capacity_lines = LINES_PER_CONTAINER * 5
    fitted = []
    lines_used = 0
    hidden = 0
    for block in blocks:
        if lines_used + len(block["lines"]) <= capacity_lines:
            fitted.append(block)
            lines_used += len(block["lines"])
        else:
            hidden += len(block["numbers"])
    overflow = hidden > 0
    blocks = fitted

    blank_rows = [
        {"container_no": "", "container_no_2": "", "net_wt": "",
         "lines": _chunks([]), "numbers": [], "blank": True}
        for _ in range(BLANK_BLOCKS if not overflow else 0)
    ]
    rows = []
    for index, block in enumerate(blocks):
        block["first"] = index == 0
        block["blank"] = False
        rows.append(block)
    rows.extend(blank_rows)

    report = slip.report if slip.report_id else None
    specialist, chemist = qc_names(slip)
    total_numbers = sum(len(block["numbers"]) for block in blocks) + hidden
    return {
        "date": slip.date.strftime("%d/%m/%Y") if slip.date else "",
        "shift": report.shift_group if report is not None else "",
        "product": slip.product or "",
        "country": slip.country or "",
        "customer": slip.customer_name or "",
        "dom_exp": slip.dom_exp or "",
        "packing": slip.packing or "",
        "bn": slip.bn or slip.batch_no or "",
        "net_wt": _num(slip.net_wt),
        "gross_total": _num(slip.gross_wt),
        "premission_no": slip.premission_no or "",
        "blocks": blocks,
        "rows": rows,
        "rowspan": max(len(blocks), 1),
        "blank_rows": blank_rows,
        "overflow": overflow,
        "hidden_numbers": hidden,
        "overflow_note": (
            "الوردية دي محتاجة صفحة تانية — {n} رقم مش ظاهر على الورقة دي".format(n=hidden)
            if overflow else ""
        ),
        "qc_specialist": specialist,
        "qc_chemist": chemist,
        "form_code": FORM_CODE,
        "page": FORM_PAGE,
        "amend_date": FORM_AMEND_DATE,
        "issue_date": FORM_ISSUE_DATE,
        "issue_no": FORM_ISSUE_NO,
        "total_bags": total_numbers,
    }


# --------------------------------------------------------------- PDF

COLUMNS = [
    ("Product", 62), ("Country", 60), ("Customer", 66), ("DOM / EXP", 52),
    ("Packing", 52), ("B.N", 58), ("Net.WT", 40), ("Gross WT", 48),
    ("Premission No", 96), ("Container No.", 80),
]
BAGS_WIDTH = 168
BAGS_COL_WIDTH = BAGS_WIDTH / NUMBERS_PER_LINE

GREEN = (0.85, 0.90, 0.80)
INK = (0.06, 0.09, 0.16)


class _Rotated:
    """نص مايل في خانة: بيتكتب على canvas بالزاوية اللي عايزها."""

    def __init__(self, text, angle=90, size=7, bold=False):
        self.text = text
        self.angle = angle
        self.size = size
        self.bold = bold


def render_pdf(data):
    """الورقة PDF — رسم مباشر على canvas عشان الخلايا المدمجة والنص المايل."""
    from reportlab.pdfgen import canvas as pdf_canvas
    from reportlab.lib.pagesizes import A4, landscape

    base_pdf._register()
    buffer = io.BytesIO()
    width, height = landscape(A4)
    page = pdf_canvas.Canvas(buffer, pagesize=(width, height))
    page.setTitle("Loading Report")

    left, right = 24, width - 24
    top = height - 30

    def text(x, y, value, size=8, bold=False, align="left"):
        page.setFont(base_pdf._FONT_BOLD if bold else base_pdf._FONT, size)
        page.setFillColorRGB(*INK)
        shaped = base_pdf.ar(value) if value else ""
        if align == "center":
            page.drawCentredString(x, y, shaped)
        elif align == "right":
            page.drawRightString(x, y, shaped)
        else:
            page.drawString(x, y, shaped)

    # ---- الرأس
    header_bottom = top - 52
    page.setLineWidth(0.9)
    page.line(left, header_bottom, right, header_bottom)
    text(left + 14, header_bottom + 18, "EVERGROW", size=18, bold=True)
    text(left + 14, header_bottom + 7, "For Speciality Fertilizers", size=7)
    text(right - 14, header_bottom + 18, "EVERGROW", size=18, bold=True, align="right")
    text(right - 14, header_bottom + 7, "إيفر جرو", size=8, align="right")

    title_bottom = header_bottom - 20
    page.line(left, title_bottom, right, title_bottom)
    text((left + right) / 2, title_bottom + 6, "Loading Report", size=11, bold=True, align="center")

    meta_bottom = title_bottom - 20
    page.line(left, meta_bottom, right, meta_bottom)
    split = right - 210
    page.line(split, meta_bottom, split, title_bottom)
    page.line(right - 120, meta_bottom, right - 120, title_bottom)
    text(left + 6, meta_bottom + 6, "Date :-", size=8, bold=True)
    text((left + split) / 2, meta_bottom + 6, data["date"], size=9.5, bold=True, align="center")
    text(split + 6, meta_bottom + 6, "Shift :-", size=8, bold=True)
    text(right - 60, meta_bottom + 6, data["shift"], size=10, bold=True, align="center")

    # ---- أعمدة الجدول
    header_height = 15
    header_top = meta_bottom
    header_row_bottom = header_top - header_height
    x_positions = []
    x = left
    for _label, column_width in COLUMNS:
        x_positions.append(x)
        x += column_width
    bags_x = x

    page.setFillColorRGB(*GREEN)
    page.rect(left, header_row_bottom, right - left, header_height, stroke=1, fill=1)
    page.setFillColorRGB(*INK)
    for index, (label, column_width) in enumerate(COLUMNS):
        text(x_positions[index] + column_width / 2, header_row_bottom + 4.5, label, size=6.5,
             bold=True, align="center")
    text((bags_x + right) / 2, header_row_bottom + 8.5, "Bags No", size=6.5, bold=True,
         align="center")
    page.setLineWidth(0.4)
    page.line(bags_x, header_row_bottom, bags_x, header_top)
    for index in range(1, NUMBERS_PER_LINE):
        line_x = bags_x + BAGS_COL_WIDTH * index
        page.line(line_x, header_row_bottom, line_x, header_top)
    page.line(bags_x, header_row_bottom + 7, right, header_row_bottom + 7)

    # ---- الجسم
    line_height = 11.5
    blocks = data["blocks"] + [
        {"container_no": "", "container_no_2": "", "net_wt": "", "gross_wt": "",
         "lines": _chunks([]), "numbers": [], "blank": True}
        for _ in range(len(data["blank_rows"]))
    ]
    body_top = header_row_bottom
    block_heights = [len(block["lines"]) * line_height for block in blocks]
    body_bottom = body_top - sum(block_heights)

    # الخانات المشتركة بتتكرر على كل صف حاوية (زي الفورم الأصلي)
    shared = [data["product"], data["country"], data["customer"], data["dom_exp"],
              data["packing"], data["bn"]]

    # Gross WT مدمج على صفوف الحاويات المسجلة بس (المسافات الفاضية برة الدمج)
    gross_x = x_positions[7]
    gross_width = COLUMNS[7][1]
    filled_bottom = body_top - sum(block_heights[:len(data["blocks"])])

    y = body_top
    for block in blocks:
        block_height = len(block["lines"]) * line_height
        block_bottom = y - block_height
        page.setLineWidth(0.9)
        page.line(left, block_bottom, gross_x, block_bottom)
        page.line(gross_x + gross_width, block_bottom, right, block_bottom)
        page.setLineWidth(0.4)
        for line_index in range(1, len(block["lines"])):
            page.line(left, y - line_index * line_height, right, y - line_index * line_height)

        # الخانات المشتركة لكل صف
        if not block.get("blank"):
            for column_index, value in enumerate(shared):
                text(x_positions[column_index] + COLUMNS[column_index][1] / 2,
                     block_bottom + block_height / 2 - 3, value, size=7.5, align="center")

        # Net.WT لكل حاوية
        text(x_positions[6] + COLUMNS[6][1] / 2, block_bottom + block_height / 2 - 3,
             block["net_wt"], size=7.5, align="center")

        # Premission No لكل بلوك + الملاحظة المايلة
        prem_x = x_positions[8]
        prem_width = COLUMNS[8][1]
        if not block.get("blank"):
            text(prem_x + prem_width - 6, block_bottom + block_height / 2 - 3,
                 data["premission_no"], size=8, bold=True, align="right")
            text(prem_x + prem_width / 2, block_bottom + block_height / 2 - 13,
                 "44.49 طن شهادة صادرة من هيئة", size=6.4, align="center")

        # Container No: نص مايل جوه الخانة
        label = block["container_no"]
        if block["container_no_2"]:
            label = f"{label} / {block['container_no_2']}"
        if label:
            page.saveState()
            page.translate(x_positions[9] + 7, block_bottom + 7)
            page.rotate(45)
            text(0, 0, label, size=6.5, bold=True)
            page.restoreState()

        # أرقام البجزات
        for line_index, line in enumerate(block["lines"]):
            line_y = y - (line_index + 1) * line_height + 3.5
            for number_index, number in enumerate(line):
                if not number:
                    continue
                cell_x = bags_x + BAGS_COL_WIDTH * number_index + BAGS_COL_WIDTH / 2
                text(cell_x, line_y, number, size=7, align="center")

        y = block_bottom

    # Gross WT: خانة واحدة مدمجة على صفوف الحاويات، والقيمة في نصها بالظبط
    page.setFillColorRGB(1, 1, 1)
    page.setLineWidth(0.6)
    page.rect(gross_x, filled_bottom, gross_width, body_top - filled_bottom, stroke=1, fill=1)
    page.setFillColorRGB(*INK)
    text(gross_x + gross_width / 2, (body_top + filled_bottom) / 2 - 3, data["gross_total"],
         size=8.5, bold=True, align="center")

    # خطوط الأعمدة على الجسم كله
    page.setLineWidth(0.5)
    for column_index in range(1, len(COLUMNS)):
        if column_index == 8:
            page.line(x_positions[column_index], body_top, x_positions[column_index], body_top)
            page.line(x_positions[column_index], filled_bottom, x_positions[column_index], body_bottom)
            continue
        page.line(x_positions[column_index], body_top, x_positions[column_index], body_bottom)
    for index in range(1, NUMBERS_PER_LINE):
        line_x = bags_x + BAGS_COL_WIDTH * index
        page.line(line_x, body_top, line_x, body_bottom)

    # ---- ملاحظة تجاوز الصفحة (من غير تصغير الخط)
    if data.get("overflow"):
        text((left + right) / 2, body_bottom - 12, data["overflow_note"], size=8, bold=True,
             align="center")

    # ---- التوقيعات وشريط الكود
    sign_bottom = body_bottom - (28 if data.get("overflow") else 18)
    page.setLineWidth(0.9)
    page.line(left, sign_bottom, right, sign_bottom)
    page.line((left + right) / 2, sign_bottom, (left + right) / 2, body_bottom)
    text(left + 8, sign_bottom + 5, "QC Specialist /", size=8, bold=True)
    text((left + right) / 2 - 8, sign_bottom + 5, data["qc_specialist"], size=9.5, bold=True,
         align="right")
    text((left + right) / 2 + 8, sign_bottom + 5, "QC Chemist /", size=8, bold=True)
    text(right - 8, sign_bottom + 5, data["qc_chemist"], size=9.5, bold=True, align="right")

    strip_bottom = sign_bottom - 15
    page.line(left, strip_bottom, right, strip_bottom)
    for ratio in (0.17, 0.34, 0.62, 0.80):
        page.line(left + (right - left) * ratio, strip_bottom,
                  left + (right - left) * ratio, sign_bottom)
    text(left + 6, strip_bottom + 4.5, data["form_code"], size=6.5)
    text(left + (right - left) * 0.255, strip_bottom + 4.5, data["page"], size=6.5, align="center")
    text(left + (right - left) * 0.48, strip_bottom + 4.5,
         f"Amend. Date : {data['amend_date']}", size=6.5, align="center")
    text(left + (right - left) * 0.71, strip_bottom + 4.5,
         f"Issue date: {data['issue_date']}", size=6.5, align="center")
    text(right - 6, strip_bottom + 4.5, f"Issue No./ Amend. No: {data['issue_no']}", size=6.5,
         align="right")

    # إطار الورقة
    page.setLineWidth(1.1)
    page.rect(left, strip_bottom, right - left, top - strip_bottom)

    page.showPage()
    page.save()
    return buffer.getvalue()


def render_xlsx(data):
    """نفس أرقام الورقة في إكسل: صف لكل سطر بجزات، والأعمدة زي الفورم."""
    import io as _io

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from django.utils.translation import gettext as _t

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Loading Report"
    sheet.sheet_view.rightToLeft = True

    head_font = Font(bold=True, color="FFFFFF", size=11)
    head_fill = PatternFill("solid", fgColor="1E448D")

    sheet["A1"] = "Loading Report"
    sheet["A1"].font = Font(bold=True, size=13, color="1E448D")
    sheet["A2"] = f"Date :- {data['date']}"
    sheet["C2"] = f"Shift :- {data['shift']}"

    columns = ["Product", "Country", "Customer", "DOM / EXP", "Packing", "B.N",
               "Net.WT", "Gross WT", "Premission No", "Container No."] + \
              [f"Bags {index}" for index in range(1, NUMBERS_PER_LINE + 1)]
    for position, label in enumerate(columns, start=1):
        cell = sheet.cell(row=4, column=position, value=label)
        cell.font = head_font
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center")

    row_number = 5
    for block in data["blocks"]:
        for line_index, line in enumerate(block["lines"]):
            values = [
                data["product"], data["country"], data["customer"], data["dom_exp"],
                data["packing"], data["bn"], block["net_wt"],
                data["gross_total"] if line_index == 0 else "",
                data["premission_no"] if line_index == 0 else "",
                block["container_no"] if line_index == 0 else "",
            ] + list(line)
            for position, value in enumerate(values, start=1):
                sheet.cell(row=row_number, column=position, value=value)
            row_number += 1

    row_number += 1
    sheet.cell(row=row_number, column=1, value="QC Specialist /")
    sheet.cell(row=row_number, column=3, value=data["qc_specialist"])
    sheet.cell(row=row_number, column=6, value="QC Chemist /")
    sheet.cell(row=row_number, column=8, value=data["qc_chemist"])

    row_number += 2
    sheet.cell(row=row_number, column=1,
               value=f"{data['form_code']} · {data['page']} · Amend. Date : {data['amend_date']} "
                     f"· Issue date: {data['issue_date']} · Issue No./ Amend. No: {data['issue_no']}")

    for position, width in enumerate([12, 12, 14, 10, 10, 12, 8, 10, 14, 16] + [8] * 5, start=1):
        sheet.column_dimensions[chr(64 + position) if position <= 26 else "A"].width = width

    buffer = _io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
