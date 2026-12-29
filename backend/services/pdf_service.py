import datetime
import io
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from num2words import num2words
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from schemas.payroll import CalculationPolicy, ValidatedEmployeeRecord
from services.column_mapper import (
    EMPLOYER_CONTRIBUTION_FIELDS,
    FIELD_DEFS_BY_NAME,
    is_employer_side_header,
)
from services.payroll_calculator import format_indian_currency

PAGE_W, PAGE_H = A4
MARGIN = 30
CONTENT_W = PAGE_W - (MARGIN * 2)  # ~535.28 pt
INNER_PAD = 12
TABLE_W = CONTENT_W - (INNER_PAD * 2)  # ~511.28 pt

SLATE_900 = colors.HexColor("#0F172A")
SLATE_700 = colors.HexColor("#334155")
SLATE_500 = colors.HexColor("#64748B")
SLATE_200 = colors.HexColor("#E2E8F0")
SLATE_100 = colors.HexColor("#F1F5F9")
SLATE_50 = colors.HexColor("#F8FAFC")
EMERALD_700 = colors.HexColor("#047857")
EMERALD_50 = colors.HexColor("#ECFDF5")


def _safe_text(val: object, default: str = "—") -> str:
    if val is None:
        return default
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return default
    return escape(s)


def _field_label(key: str) -> str:
    fdef = FIELD_DEFS_BY_NAME.get(key)
    if fdef:
        return fdef["label"]
    return key.replace("_", " ").title()


def amount_in_words_indian(amount_val: Decimal | str) -> str:
    """Convert a Decimal amount to Indian English currency words (handling rupees & paise)."""
    try:
        dec = amount_val if isinstance(amount_val, Decimal) else Decimal(str(amount_val))
    except Exception:
        return f"{amount_val} Rupees Only"

    neg = dec < 0
    dec = abs(dec).quantize(Decimal("0.01"))
    rupees = int(dec)
    paise = int((dec - rupees) * 100)

    try:
        rupee_words = num2words(rupees, lang="en_IN").replace(",", "").title()
        if paise > 0:
            paise_words = num2words(paise, lang="en_IN").replace(",", "").title()
            text = f"{rupee_words} Rupees and {paise_words} Paise Only"
        else:
            text = f"{rupee_words} Rupees Only"
    except Exception:
        text = f"{format_indian_currency(dec)} Rupees Only"

    return f"Minus {text}" if neg else text


def _build_scaled_logo(logo_bytes: Optional[bytes], max_w: float = 105, max_h: float = 52) -> Optional[Image]:
    if not logo_bytes:
        return None
    try:
        reader = ImageReader(io.BytesIO(logo_bytes))
        orig_w, orig_h = reader.getSize()
        if not orig_w or not orig_h:
            return None
        aspect = float(orig_h) / float(orig_w)
        target_w = max_w
        target_h = target_w * aspect
        if target_h > max_h:
            target_h = max_h
            target_w = target_h / aspect
        return Image(io.BytesIO(logo_bytes), width=target_w, height=target_h)
    except Exception:
        return None


def _draw_page_border(canvas, doc) -> None:
    """Draw a crisp outer frame and page footer consistently on every generated page."""
    canvas.saveState()
    canvas.setStrokeColor(SLATE_900)
    canvas.setLineWidth(1.2)
    canvas.rect(MARGIN, MARGIN, CONTENT_W, PAGE_H - (MARGIN * 2))

    # Subtle bottom footer inside the border
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(SLATE_500)
    canvas.drawCentredString(
        PAGE_W / 2,
        MARGIN + 10,
        f"This is a computer-generated payslip and does not require a signature.  |  Page {doc.page}",
    )
    canvas.restoreState()


def generate_payslip_pdf(
    record: ValidatedEmployeeRecord,
    company_info: Dict[str, Optional[str]],
    period_month: str,
    period_year: int,
    logo_bytes: Optional[bytes] = None,
    policy: Optional[CalculationPolicy] = None,
    generated_at: Optional[datetime.datetime] = None,
) -> bytes:
    """
    Generate a clean, branded, dynamic-height A4 PDF payslip for a single validated employee record.
    Handles long names, large salary values, aspect-preserving logos, and multi-page overflow safely.
    """
    cfg = policy or CalculationPolicy()
    gen_dt = generated_at or datetime.datetime.now()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN + INNER_PAD,
        rightMargin=MARGIN + INNER_PAD,
        topMargin=MARGIN + INNER_PAD,
        bottomMargin=MARGIN + 26,
        title=f"Payslip - {record.employee_name or ''} - {period_month} {period_year}",
        author=str(company_info.get("name") or "SlipStack"),
    )

    # Typography styles
    s_company = ParagraphStyle("Company", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=SLATE_900)
    s_addr = ParagraphStyle("Addr", fontName="Helvetica", fontSize=8.5, leading=11, textColor=SLATE_500)
    s_banner = ParagraphStyle("Banner", fontName="Helvetica-Bold", fontSize=11, leading=14, alignment=TA_CENTER, textColor=colors.white)
    s_banner_sub = ParagraphStyle("BannerSub", fontName="Helvetica", fontSize=7.5, leading=10, alignment=TA_CENTER, textColor=colors.HexColor("#CBD5E1"))
    s_label = ParagraphStyle("Label", fontName="Helvetica-Bold", fontSize=8, leading=10.5, textColor=SLATE_700)
    s_value = ParagraphStyle("Value", fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=SLATE_900, wordWrap="CJK")
    s_th = ParagraphStyle("TH", fontName="Helvetica-Bold", fontSize=8.3, leading=10.5, textColor=SLATE_900)
    s_th_r = ParagraphStyle("THR", fontName="Helvetica-Bold", fontSize=8.3, leading=10.5, textColor=SLATE_900, alignment=TA_RIGHT)
    s_td = ParagraphStyle("TD", fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=SLATE_700, wordWrap="CJK")
    s_td_r = ParagraphStyle("TDR", fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=SLATE_900, alignment=TA_RIGHT)
    s_td_bold = ParagraphStyle("TDB", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=SLATE_900)
    s_td_bold_r = ParagraphStyle("TDBR", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=SLATE_900, alignment=TA_RIGHT)
    s_net_label = ParagraphStyle("NetL", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=SLATE_900)
    s_net_val = ParagraphStyle("NetV", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=EMERALD_700, alignment=TA_RIGHT)
    s_words = ParagraphStyle("Words", fontName="Helvetica-Bold", fontSize=8.5, leading=11.5, textColor=SLATE_700)
    s_sec = ParagraphStyle("Sec", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=SLATE_500, alignment=TA_LEFT)

    elements: List = []

    # 1. Company Header (Logo + Info)
    company_name = _safe_text(company_info.get("name"), "Company Name Not Configured").upper()
    company_addr = _safe_text(company_info.get("address"), "")
    contact_parts = []
    if company_info.get("email"):
        contact_parts.append(f"Email: {_safe_text(company_info.get('email'))}")
    if company_info.get("phone"):
        contact_parts.append(f"Phone: {_safe_text(company_info.get('phone'))}")
    if company_info.get("website"):
        contact_parts.append(_safe_text(company_info.get("website")))
    contact_line = "  |  ".join(contact_parts)

    company_text_block = [Paragraph(company_name, s_company)]
    if company_addr:
        company_text_block.append(Spacer(1, 2))
        company_text_block.append(Paragraph(company_addr.replace("\n", "<br/>"), s_addr))
    if contact_line:
        company_text_block.append(Spacer(1, 2))
        company_text_block.append(Paragraph(contact_line, s_addr))

    logo_img = _build_scaled_logo(logo_bytes)
    if logo_img:
        hdr_tbl = Table([[logo_img, company_text_block]], colWidths=[115, TABLE_W - 115])
        hdr_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (0, 0), 2),
            ("RIGHTPADDING", (0, 0), (0, 0), 8),
            ("LEFTPADDING", (1, 0), (1, 0), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
    else:
        hdr_tbl = Table([[company_text_block]], colWidths=[TABLE_W])
        hdr_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))

    elements.append(hdr_tbl)
    elements.append(Spacer(1, 6))

    # 2. Payroll Period Banner
    title_str = f"PAY SLIP — {_safe_text(period_month).upper()} {period_year}"
    meta_str = f"Generated on: {gen_dt.strftime('%d-%m-%Y')}"
    banner_tbl = Table(
        [[Paragraph(title_str, s_banner)], [Paragraph(meta_str, s_banner_sub)]],
        colWidths=[TABLE_W],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SLATE_900),
        ("TOPPADDING", (0, 0), (0, 0), 7),
        ("BOTTOMPADDING", (0, 0), (0, 0), 1),
        ("TOPPADDING", (0, 1), (0, 1), 0),
        ("BOTTOMPADDING", (0, 1), (0, 1), 6),
    ]))
    elements.append(banner_tbl)
    elements.append(Spacer(1, 10))

    # 3. Employee Details Grid (2 pairs per row, dynamic heights)
    nd = record.normalized_data or {}
    emp_pairs: List[Tuple[str, object]] = [
        ("Employee Name", record.employee_name),
        ("Employee ID", record.employee_code),
        ("Designation", nd.get("designation")),
        ("Department", nd.get("department")),
        ("Location", nd.get("location")),
        ("Date of Joining", nd.get("date_of_joining")),
        ("Working Days", nd.get("working_days")),
        ("Days Present", nd.get("days_present")),
        ("Loss of Pay (LOP)", nd.get("lop_days")),
        ("PAN", nd.get("pan")),
        ("UAN", nd.get("uan")),
        ("PF Number", nd.get("pf_no")),
        ("ESIC Number", nd.get("esic_no")),
    ]
    if cfg.show_bank_details_on_slip:
        emp_pairs.extend([
            ("Bank Name", nd.get("bank_name")),
            ("Bank Account No", nd.get("bank_account_no")),
            ("IFSC Code", nd.get("ifsc_code")),
        ])

    # Keep fields that are present, always keeping Employee Name & ID
    filtered_pairs = [
        (lbl, val)
        for lbl, val in emp_pairs
        if lbl in {"Employee Name", "Employee ID"} or (val is not None and str(val).strip() != "")
    ]

    emp_rows = []
    for i in range(0, len(filtered_pairs), 2):
        l1, v1 = filtered_pairs[i]
        row_cells = [Paragraph(l1, s_label), Paragraph(_safe_text(v1), s_value)]
        if i + 1 < len(filtered_pairs):
            l2, v2 = filtered_pairs[i + 1]
            row_cells.extend([Paragraph(l2, s_label), Paragraph(_safe_text(v2), s_value)])
        else:
            row_cells.extend(["", ""])
        emp_rows.append(row_cells)

    col_w_lbl = TABLE_W * 0.19
    col_w_val = TABLE_W * 0.31
    emp_tbl = Table(emp_rows, colWidths=[col_w_lbl, col_w_val, col_w_lbl, col_w_val])
    emp_tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, SLATE_200),
        ("BACKGROUND", (0, 0), (0, -1), SLATE_50),
        ("BACKGROUND", (2, 0), (2, -1), SLATE_50),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(emp_tbl)
    elements.append(Spacer(1, 12))

    # 4. Earnings & Deductions Side-by-Side Table (STRICT: employee-facing only; NO employer contributions)
    calc = record.calculation
    earn_items = [
        (_field_label(k), v)
        for k, v in calc.earnings.items()
        if k not in EMPLOYER_CONTRIBUTION_FIELDS and not is_employer_side_header(k)
    ]
    ded_items = [
        (_field_label(k), v)
        for k, v in calc.deductions.items()
        if k not in EMPLOYER_CONTRIBUTION_FIELDS and not is_employer_side_header(k)
    ]

    # Always include at least one row
    row_count = max(len(earn_items), len(ded_items), 1)
    sal_rows = [[
        Paragraph("EARNINGS", s_th),
        Paragraph("AMOUNT (₹)", s_th_r),
        Paragraph("DEDUCTIONS", s_th),
        Paragraph("AMOUNT (₹)", s_th_r),
    ]]

    for i in range(row_count):
        e_lbl, e_amt = earn_items[i] if i < len(earn_items) else ("", "")
        d_lbl, d_amt = ded_items[i] if i < len(ded_items) else ("", "")
        sal_rows.append([
            Paragraph(_safe_text(e_lbl, ""), s_td),
            Paragraph(format_indian_currency(e_amt, cfg.decimal_places) if e_amt != "" else "", s_td_r),
            Paragraph(_safe_text(d_lbl, ""), s_td),
            Paragraph(format_indian_currency(d_amt, cfg.decimal_places) if d_amt != "" else "", s_td_r),
        ])

    # Totals row
    sal_rows.append([
        Paragraph("Gross Earnings", s_td_bold),
        Paragraph(format_indian_currency(calc.effective_gross, cfg.decimal_places), s_td_bold_r),
        Paragraph("Total Deductions", s_td_bold),
        Paragraph(format_indian_currency(calc.effective_deductions, cfg.decimal_places), s_td_bold_r),
    ])

    amt_w = TABLE_W * 0.17
    lbl_w = (TABLE_W - amt_w * 2) / 2
    sal_tbl = Table(sal_rows, colWidths=[lbl_w, amt_w, lbl_w, amt_w], repeatRows=1)
    sal_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SLATE_100),
        ("BACKGROUND", (0, -1), (-1, -1), SLATE_50),
        ("BOX", (0, 0), (-1, -1), 0.8, SLATE_900),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, SLATE_200),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, SLATE_900),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, SLATE_900),
        ("LINEBEFORE", (2, 0), (2, -1), 0.8, SLATE_900),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(sal_tbl)
    elements.append(Spacer(1, 10))

    # 5. Net Salary Summary Box
    net_tbl = Table(
        [[
            Paragraph("NET SALARY PAYABLE", s_net_label),
            Paragraph(f"Rs. {format_indian_currency(calc.effective_net, cfg.decimal_places)}", s_net_val),
        ]],
        colWidths=[TABLE_W * 0.55, TABLE_W * 0.45],
    )
    net_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), EMERALD_50),
        ("BOX", (0, 0), (-1, -1), 1.0, EMERALD_700),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    elements.append(net_tbl)
    elements.append(Spacer(1, 6))

    # Amount in words
    words_text = amount_in_words_indian(calc.effective_net)
    elements.append(Paragraph(f"<b>Amount in Words:</b> {_safe_text(words_text)}", s_words))
    # STRICT RULE: Employee-facing payslips NEVER display Employer Contributions.

    # Note on payment summary if bank account is shown
    if cfg.show_bank_details_on_slip and nd.get("bank_name"):
        elements.append(Spacer(1, 10))
        pay_info = f"<b>Payment Mode:</b> Bank Transfer — {_safe_text(nd.get('bank_name'))}"
        if nd.get("bank_account_no"):
            pay_info += f" (A/c: {_safe_text(nd.get('bank_account_no'))})"
        elements.append(Paragraph(pay_info, s_addr))

    doc.build(elements, onFirstPage=_draw_page_border, onLaterPages=_draw_page_border)
    return buffer.getvalue()


def validate_pdf_bytes(pdf_bytes: bytes) -> Tuple[bool, int, Optional[str]]:
    """Validate that generated bytes form a readable, non-empty PDF document."""
    if not pdf_bytes or len(pdf_bytes) < 200:
        return False, 0, "Generated PDF is empty or truncated"
    if not pdf_bytes.startswith(b"%PDF-"):
        return False, 0, "Generated bytes missing PDF header"
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
        if page_count < 1:
            return False, 0, "Generated PDF contains zero pages"
        return True, page_count, None
    except Exception as exc:
        return False, 0, f"PDF validation parse error: {exc}"


def merge_pdfs(pdf_bytes_list: List[bytes]) -> bytes:
    """Merge multiple validated single-employee payslip PDFs into a single combined PDF document."""
    if not pdf_bytes_list:
        raise ValueError("Cannot build combined PDF from an empty list of payslips")
    writer = PdfWriter()
    for raw in pdf_bytes_list:
        reader = PdfReader(io.BytesIO(raw))
        for page in reader.pages:
            writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    writer.close()
    return out.getvalue()
