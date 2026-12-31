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


def _chunks(numbers, lines=LINES_PER_CONTAINER):
    """أرقام البجزة: خمسة في السطر، وبعدد السطور المطلوب للحاوية."""
    numbers = [str(number) for number in numbers]
    lines_needed = lines
    lines = []
    for start in range(0, len(numbers), NUMBERS_PER_LINE):
        line = numbers[start:start + NUMBERS_PER_LINE]
        lines.append(line + [""] * (NUMBERS_PER_LINE - len(line)))
    while len(lines) < lines_needed:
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
    sacks = slip.is_sacks

    blocks = []
    for index, container in enumerate(containers):
        # الشكاير مش مرقّمة: مفيش أرقام تتطبع، والخانات تفضل فاضية
        container_numbers = [] if sacks else container.numbers
        if sacks:
            lines_needed = ROWS_PER_BLOCK
        else:
            # البلوك ٢٥ خانة دايمًا (٥×٥): الحاوية ٢٢ طن بتاخد ٢٢ رقم وتسيب ٣
            # خانات فاضية. سطر زيادة بس لو الأرقام عدّت ٢٥.
            lines_needed = max(
                ROWS_PER_BLOCK,
                (len(container_numbers) + NUMBERS_PER_LINE - 1) // NUMBERS_PER_LINE)
        # Net.WT وزن البجزة الواحدة (خاصية الشحنة) بيتكرر؛ Gross WT إجمالي
        # الحاوية لو مسجّل، وإلا إجمالي الشحنة مرة واحدة في أول بلوك
        gross = getattr(container, "gross_wt", None)
        if gross is None and index == 0:
            gross = slip.gross_wt
        blocks.append({
            "container_no": container.container_no or "",
            "container_no_2": "",
            "packing": container.packing or slip.packing or "",
            # Net.WT للبلوك = أطنان الحاوية نفسها، وهي نفس القيمة اللي عدد
            # الأرقام بيتحسب منها — فالسطر والعدد ما يتناقضوش
            "net_wt": _num(container.net_wt if container.net_wt is not None else slip.net_wt),
            "gross_wt": _num(gross) if gross not in (None, "") else "",
            "lines": _chunks(container_numbers, lines_needed) if container_numbers
            else [[""] * BAGS_COLUMNS for _ in range(lines_needed)],
            "numbers": container_numbers,
        })

    # البلوكات كلها بترجع؛ التقسيم على صفحات بيحصل وقت الرسم (render_pdf)
    rows = []
    for block in blocks:
        block["first"] = False
        block["blank"] = False
        rows.append(block)
    hidden = 0

    report = slip.report if slip.report_id else None
    specialist, chemist = qc_names(slip)
    if report is not None:
        specialist = report.qc_specialist_name or specialist
        chemist = report.qc_chemist_name or chemist
    total_numbers = sum(len(block["numbers"]) for block in blocks)
    overflow_note = ""
    if len(blocks) > MAX_BLOCKS:
        overflow_note = (
            f"الوردية فيها {len(blocks)} حاوية — أكبر من {MAX_BLOCKS}، "
            f"مطبوع {MAX_BLOCKS} والباقي مش مطبوع. محتاج قرار."
        ) + hidden
    return {
        "date": slip.date.strftime("%d/%m/%Y") if slip.date else "",
        "shift": report.shift_group if report is not None else "",
        "product": "DCP",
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
        "blank_rows": [],
        "overflow": False,
        "hidden_numbers": 0,
        "overflow_note": "",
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

# هندسة الورقة من ملف الإكسل بتاعه: A1:O4 لوجو، A5:O6 العنوان، صف ٧ التاريخ
# والوردية، صف ٨ العناوين، ٥ بلوكات × ٥ سطور، صف ٣٤ فاصل، ٣٥ التواقيع، ٣٦ فاصل،
# ٣٧ شريط الكود. المقاسات بالنسبة لصفحة A4 عرضية.
SHEET_MARGIN_X = 24
SHEET_MARGIN_TOP = 26

# نسب أعمدة الإكسل (A..O) من عرض الصفحة
COLUMN_WEIGHTS = [21.71, 17.57, 24.71, 12.0, 12.0, 26.43, 22.14, 24.71, 31.43, 24.71,
                  20.29, 4.06, 4.06, 4.06, 4.06]
BAGS_COLUMNS = 5
BLOCKS = 5
ROWS_PER_BLOCK = 5

MAX_BLOCKS = 10

GREEN = (0.80, 0.89, 0.72)
INK = (0.06, 0.09, 0.16)


LOADING_TYPE_ORDER = ["bags-export", "sacks-export", "bulk-export", "bags-local",
                      "bags-industrial", "sacks-local"]


def _blocks_for_slip(slip):
    """بلوكات ورقة التحميل: حاوية واحدة = بلوك واحد، وأرقامها لو نوعها مرقّم."""
    from dcp import loading_form as _self

    data = form_data(slip)
    blocks = []
    for block in data["blocks"]:
        block.update({
            "country": slip.country or "",
            "customer": slip.customer_name or "",
            "bn": slip.bn or slip.batch_no or "",
            "premission_no": slip.premission_no or "",
            "packing": block.get("packing") or slip.packing or "",
            "dom_exp": slip.dom_exp or "",
        })
        blocks.append(block)
    return blocks


def shift_form(report):
    """ورقة واحدة للوردية: كل حاوية حمّلتها الوردية، أي نوع، بلوك لكل حاوية بالترتيب.

    النوع مش نموذج منفصل — النوع بيظهر في خانة Packing. الحاوية اللي نوعها مش
    مرقّم (شكاير/بالك) خانات أرقامها فاضية، والشبكة زي ما هي.
    """
    from dcp.models import LoadingSlip

    slips = list(
        LoadingSlip.objects.filter(report=report).order_by("created_at", "pk")
    )
    blocks = []
    for slip in slips:
        blocks.extend(_blocks_for_slip(slip))

    specialist = report.qc_specialist_name if report is not None else ""
    chemist = report.qc_chemist_name if report is not None else ""
    if not (specialist or chemist) and slips:
        specialist, chemist = qc_names(slips[0])
    total_numbers = sum(len(block["numbers"]) for block in blocks)
    overflow_note = ""
    if len(blocks) > MAX_BLOCKS:
        overflow_note = (
            f"الوردية فيها {len(blocks)} حاوية — أكبر من {MAX_BLOCKS}، "
            f"مطبوع {MAX_BLOCKS} والباقي مش مطبوع. محتاج قرار."
        )
    return {
        "date": report.date.strftime("%d/%m/%Y") if report and report.date else "",
        "shift": report.shift_group if report is not None else "",
        "product": "DCP",
        "country": "", "customer": "", "dom_exp": "", "packing": "", "bn": "",
        "net_wt": "", "gross_total": "",
        "premission_no": "",
        "blocks": blocks,
        "rows": blocks,
        "rowspan": max(len(blocks), 1),
        "blank_rows": [],
        "overflow": bool(overflow_note),
        "hidden_numbers": 0,
        "overflow_note": overflow_note,
        "qc_specialist": specialist,
        "qc_chemist": chemist,
        "form_code": FORM_CODE,
        "page": FORM_PAGE,
        "amend_date": FORM_AMEND_DATE,
        "issue_date": FORM_ISSUE_DATE,
        "issue_no": FORM_ISSUE_NO,
        "total_bags": total_numbers,
    }


def _paginate(blocks, capacity_lines):
    """تقسيم البلوكات على صفحات: كل بلوك بعدد سطوره، والصفحة بتاخد اللي يدخل."""
    pages = []
    current = []
    used = 0
    for block in blocks:
        need = len(block["lines"])
        if current and used + need > capacity_lines:
            pages.append(current)
            current = []
            used = 0
        current.append(block)
        used += need
    if current:
        pages.append(current)
    return pages or [[]]


def render_pdf(data):
    """ورقة واحدة (توافق للخلف)."""
    return render_document([data])


def render_document(forms, single_page=False):
    """الورقة PDF بنفس هندسة ملف الإكسل: بلوك لكل حاوية، وسطور حسب الأطنان.

    الرقم = طن، فالحاوية ٢٠ طن تاخد ٤ سطور (٥ أرقام في السطر). البلوكات بتزيد
    بعدد حاويات الشحنة، ولو عدّت الصفحة بتكمل على صفحة تانية والشريط بيقول
    «page i of N».
    """
    from reportlab.pdfgen import canvas as pdf_canvas
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.utils import ImageReader
    from django.conf import settings

    base_pdf._register()
    buffer = io.BytesIO()
    width, height = landscape(A4)
    page = pdf_canvas.Canvas(buffer, pagesize=(width, height))
    page.setTitle("Loading Report")

    left = SHEET_MARGIN_X
    right = width - SHEET_MARGIN_X
    usable = right - left
    top = height - SHEET_MARGIN_TOP

    fixed_bands = {"logo": 34, "title": 22, "meta": 18, "header": 16,
                   "separator": 12, "sign": 16, "sep2": 8, "strip": 14, "bottom": 22}
    body_height = top - sum(fixed_bands.values())
    # هندسة ملفه: ٢٥ سطر (٥ بلوكات × ٥ سطور) في جسم الصفحة، بارتفاع سطر ثابت
    capacity_lines = BLOCKS * ROWS_PER_BLOCK
    row_height = body_height / capacity_lines
    # صفحات كل نموذج، وبعدها الترقيم مستمر على المستند كله
    form_pages = []
    for data in forms:
        blocks = list(data["blocks"])
        if single_page:
            # صفحة واحدة: اللي يدخل في ٥ بلوكات × ٥ سطور بس، والباقي بيتقال
            # عليه على الورقة نفسها بدل ما يتقص ساكت
            fitted = blocks[:MAX_BLOCKS]
            form_pages.append((data, [fitted]))
        else:
            form_pages.append((data, _paginate(blocks, capacity_lines) if blocks else [[]]))
    total_pages = sum(len(pages) for _data, pages in form_pages) or 1

    total_weight = sum(COLUMN_WEIGHTS)
    column_x, column_w = [], []
    cursor = left
    for weight in COLUMN_WEIGHTS:
        column_w.append(usable * weight / total_weight)
        column_x.append(cursor)
        cursor += column_w[-1]
    bags_left = column_x[10]
    bags_width = right - bags_left
    slot_width = bags_width / BAGS_COLUMNS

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

    def text_fit(x, y, value, box_width, size=8, bold=False):
        page.setFont(base_pdf._FONT_BOLD if bold else base_pdf._FONT, size)
        shaped = base_pdf.ar(value) if value else ""
        while shaped and page.stringWidth(
                shaped, base_pdf._FONT_BOLD if bold else base_pdf._FONT, size) > box_width - 4 \
                and size > 4.5:
            size -= 0.3
            page.setFont(base_pdf._FONT_BOLD if bold else base_pdf._FONT, size)
        page.setFillColorRGB(*INK)
        page.drawCentredString(x, y, shaped)

    page_number = 0
    for data, pages in form_pages:
      for page_blocks in pages:
        page_number += 1
        page_index = page_number
        y = top

        # اللوجو الحقيقي من ملفه
        logo_height = fixed_bands["logo"]
        logo_path = settings.BASE_DIR / "static" / "branding" / "evergrow" / "loading-report-logo.png"
        if logo_path.exists():
            page.drawImage(ImageReader(str(logo_path)), left, y - logo_height, width=usable,
                           height=logo_height, preserveAspectRatio=True, anchor="c", mask="auto")
        else:
            text((left + right) / 2, y - 20, "EVERGROW", size=18, bold=True, align="center")
        y -= logo_height
        page.setLineWidth(1.0)
        page.line(left, y, right, y)

        # العنوان
        text((left + right) / 2, y - fixed_bands["title"] / 2 - 5, "Loading Report", size=15,
             bold=True, align="center")
        y -= fixed_bands["title"]
        page.line(left, y, right, y)

        # التاريخ والوردية
        meta_height = fixed_bands["meta"]
        page.line(left, y - meta_height, right, y - meta_height)
        page.line(column_x[1], y - meta_height, column_x[1], y)
        page.line(column_x[10], y - meta_height, column_x[10], y)
        text(left + 4, y - meta_height + 5, "Date :-", size=9, bold=True)
        text_fit((column_x[1] + column_x[10]) / 2, y - meta_height + 5, data["date"],
                 column_x[10] - column_x[1], size=9, bold=True)
        text(column_x[10] + 4, y - meta_height + 5, "Shift :-", size=9, bold=True)
        text_fit((column_x[10] + right) / 2, y - meta_height + 5, data["shift"],
                 right - column_x[10], size=9.5, bold=True)
        y -= meta_height

        # العناوين بحروفه
        header_height = fixed_bands["header"]
        headers = ["Producet", "Country", "Customer", "DOM / EXP", "Packing", "B.N",
                   "Net.WT", "Gross WT", "Premission No", "Container No."]
        page.setFillColorRGB(*GREEN)
        page.rect(left, y - header_height, right - left, header_height, stroke=1, fill=1)
        page.setFillColorRGB(*INK)
        for index, label in enumerate(headers):
            text_fit(column_x[index] + column_w[index] / 2, y - header_height + 5, label,
                     column_w[index], size=7.2, bold=True)
        text((bags_left + right) / 2, y - header_height + 5, "Bags No", size=7.2, bold=True,
             align="center")
        y -= header_height

        # الجسم: بلوكات بأطوال مختلفة
        body_top = y
        if single_page:
            # ارتفاع البلوك = جسم الصفحة ÷ عدد الحاويات (لحد ١٠): ٣ حاويات
            # بلوكات طويلة، ١٠ بلوكات قصيرة، وكلهم في صفحة واحدة
            page_lines = sum(len(block["lines"]) for block in page_blocks) or 1
            row_height = body_height / page_lines
        # حجم الخط يتبع ارتفاع السطر: بلوكات كتير = سطور أقصر = خط أصغر،
        # وبسقف ٧.٤pt عشان ما نكبّرش عن مقاس الورقة الأصلي
        number_size = min(7.4, round(row_height * 0.62, 1))
        data_size = min(7.6, round(row_height * 0.62, 1))

        for block in page_blocks:
            block_height = row_height * len(block["lines"])
            bottom = y - block_height
            page.setLineWidth(1.1)
            page.line(left, bottom, right, bottom)
            page.setLineWidth(0.4)
            for line_index in range(1, len(block["lines"])):
                page.line(bags_left, y - line_index * row_height, right,
                          y - line_index * row_height)
            # نفس شبكة Bags No في كل بلوك: الخطوط الرأسية بتترسم للبلوك كله،
            # فاضي أو مليان — الخانة الفاضية خانة بنفس العرض
            for slot in range(1, BAGS_COLUMNS):
                page.line(bags_left + slot_width * slot, y, bags_left + slot_width * slot,
                          bottom)

            values = [data["product"],
                      block.get("country") or data["country"],
                      block.get("customer") or data["customer"],
                      block.get("dom_exp") or data["dom_exp"],
                      block.get("packing") or data["packing"],
                      block.get("bn") or data["bn"],
                      block["net_wt"], block.get("gross_wt", ""),
                      block.get("premission_no") or data["premission_no"],
                      block["container_no"]]
            for index, value in enumerate(values):
                text_fit(column_x[index] + column_w[index] / 2, bottom + block_height / 2 - 3,
                         value, column_w[index], size=data_size)

            for line_index, line in enumerate(block["lines"]):
                line_y = y - (line_index + 1) * row_height + row_height / 2 - 3
                for number_index, number in enumerate(line[:BAGS_COLUMNS]):
                    if not number:
                        continue
                    text(bags_left + slot_width * number_index + slot_width / 2, line_y, number,
                         size=number_size, align="center")
            y = bottom

        # الجسم بيقفل على ٢٥ سطر دايمًا: السطور اللي مش مستعملة تفضل فاضية،
        # فالتواقيع وشريط الكود على نفس الارتفاع في كل صفحة وكل نوع
        page.setLineWidth(0.4)
        body_bottom = y
        for index in range(1, 10):
            page.line(column_x[index], body_top, column_x[index], body_bottom)
        for index in range(1, BAGS_COLUMNS):
            page.line(bags_left + slot_width * index, body_top, bags_left + slot_width * index,
                      body_bottom)

        # ملاحظة صريحة لو الوردية أكبر من صفحة واحدة
        note = data.get("overflow_note") or ""
        if note:
            page.setFillColorRGB(0.7, 0.1, 0.1)
            page.setFont(base_pdf._FONT_BOLD, 7.5)
            page.drawString(left + 4, y - 9, base_pdf.ar(note))
            page.setFillColorRGB(*INK)

        # فاصل
        page.setLineWidth(0.8)
        page.line(left, y - fixed_bands["separator"], right, y - fixed_bands["separator"])
        y -= fixed_bands["separator"]

        # التواقيع
        sign_height = fixed_bands["sign"]
        page.line(left, y - sign_height, right, y - sign_height)
        page.line(column_x[8], y - sign_height, column_x[8], y)
        text(left + 6, y - sign_height + 5, "QC Specialist /", size=8.5, bold=True)
        text(left + 78, y - sign_height + 5, data["qc_specialist"] or "." * 26, size=8.5,
             bold=True)
        text(column_x[8] + 6, y - sign_height + 5, "QC Chemist /", size=8.5, bold=True)
        text(column_x[8] + 70, y - sign_height + 5, data["qc_chemist"] or "." * 22, size=8.5,
             bold=True)
        y -= sign_height

        page.line(left, y - fixed_bands["sep2"], right, y - fixed_bands["sep2"])
        y -= fixed_bands["sep2"]

        # شريط الكود
        strip_height = fixed_bands["strip"]
        page.line(left, y - strip_height, right, y - strip_height)
        bounds = [left, column_x[2], column_x[5], column_x[8], column_x[9], right]
        for edge in bounds[1:-1]:
            page.line(edge, y - strip_height, edge, y)
        text(left + 4, y - strip_height + 4, data["form_code"], size=6.5, bold=True)
        page_label = f"page {page_index} of {total_pages}"
        text((bounds[1] + bounds[2]) / 2, y - strip_height + 4, page_label, size=6.5, bold=True,
             align="center")
        text((bounds[2] + bounds[3]) / 2, y - strip_height + 4,
             f"Amend. Date : {data['amend_date']}", size=6.5, bold=True, align="center")
        text((bounds[3] + bounds[4]) / 2, y - strip_height + 4,
             f"Issue date: {data['issue_date']}", size=6.5, bold=True, align="center")
        text(right - 4, y - strip_height + 4, f"Issue No./ Amend. No: {data['issue_no']}",
             size=6.5, bold=True, align="right")
        y -= strip_height

        page.setLineWidth(1.0)
        page.rect(left, y, right - left, top - y)
        page.showPage()

    page.save()
    return buffer.getvalue()


def _fill_sheet(sheet, data):
    """ورقة إكسل واحدة بنفس أعمدة النموذج وصفوفه."""
    from openpyxl.styles import Alignment, Font, PatternFill

    sheet.sheet_view.rightToLeft = True
    head_font = Font(bold=True, color="FFFFFF", size=11)
    head_fill = PatternFill("solid", fgColor="1E448D")

    sheet["A1"] = "Loading Report"
    sheet["A1"].font = Font(bold=True, size=13, color="1E448D")
    sheet["A2"] = f"Date :- {data['date']}"
    sheet["C2"] = f"Shift :- {data['shift']}"

    columns = ["Producet", "Country", "Customer", "DOM / EXP", "Packing", "B.N",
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

    for position, width in enumerate([12, 12, 14, 10, 10, 12, 8, 10, 14, 16] + [8] * 5, start=1):
        sheet.column_dimensions[chr(64 + position)].width = width


def render_xlsx(data):
    """نفس أرقام الورقة في إكسل."""
    import io as _io

    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Loading Report"
    _fill_sheet(sheet, data)
    buffer = _io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def render_document_xlsx(forms):
    """مستند الوردية إكسل: ورقة لكل نموذج، باسم نوعه."""
    import io as _io

    from openpyxl import Workbook

    workbook = Workbook()
    workbook.remove(workbook.active)
    for index, data in enumerate(forms, start=1):
        title = (data.get("form_title") or "Loading Report")[:28]
        sheet = workbook.create_sheet(f"{index} {title}"[:31])
        _fill_sheet(sheet, data)
    if not forms:
        workbook.create_sheet("Loading Report")
    buffer = _io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
