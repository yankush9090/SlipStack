import io
from decimal import Decimal

from PIL import Image
from pypdf import PdfReader

from schemas.payroll import CalculationBreakdown, CalculationPolicy, ValidatedEmployeeRecord
from services.pdf_service import amount_in_words_indian, generate_payslip_pdf, merge_pdfs, validate_pdf_bytes
from services.reconciliation_service import reconcile_batch


def _make_sample_logo_png() -> bytes:
    img = Image.new("RGB", (240, 80), color=(5, 150, 105))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_record(emp_id="EMP001", name="Aarav Sharma", gross="12500000.50", ded="50000.00", net="12450000.50"):
    return ValidatedEmployeeRecord(
        excel_row_number=2,
        employee_code=emp_id,
        employee_name=name,
        normalized_data={
            "designation": "Principal Systems Architect & Engineering Lead",
            "department": "Platform Infrastructure",
            "location": "Bengaluru",
            "date_of_joining": "2020-01-15",
            "working_days": 30,
            "days_present": 30,
            "lop_days": 0,
            "bank_name": "HDFC Bank",
            "bank_account_no": "50100123456789",
            "ifsc_code": "HDFC0001234",
            "uan": "100123456789",
            "esic_no": "31001234560000101",
        },
        calculation=CalculationBreakdown(
            earnings={"basic": gross},
            deductions={"income_tax": ded},
            employer_contributions={"employer_pf": "1800.00"},
            calculated_gross=gross,
            calculated_deductions=ded,
            calculated_net=net,
            calculated_employer_contributions="1800.00",
            effective_gross=gross,
            effective_deductions=ded,
            effective_net=net,
        ),
        status="valid",
    )


def test_amount_in_words_indian_with_paise():
    words = amount_in_words_indian(Decimal("125432.50"))
    assert "Lakh" in words
    assert "Rupees" in words
    assert "Fifty Paise" in words


def test_generate_and_validate_pdf_with_logo_long_name_and_large_salary():
    long_name = "Venkatasubramanian Krishnamurthy Narayanan Iyer"
    rec = _make_record(name=long_name)
    pdf_bytes = generate_payslip_pdf(
        record=rec,
        company_info={
            "name": "Example Corp India Pvt Ltd",
            "address": "123 MG Road, Bengaluru - 560001",
            "email": "payroll@example.com",
            "phone": "+91 80 1234 5678",
        },
        period_month="April",
        period_year=2026,
        logo_bytes=_make_sample_logo_png(),
        policy=CalculationPolicy(show_bank_details_on_slip=True),
    )

    valid, pages, err = validate_pdf_bytes(pdf_bytes)
    assert valid is True, err
    assert pages == 1

    text = PdfReader(io.BytesIO(pdf_bytes)).pages[0].extract_text()
    assert "EMP001" in text
    assert "1,24,50,000.50" in text
    assert "Crore" in text
    # STRICT RULE: Employee-facing PDF must NEVER display employer contributions
    assert "EMPLOYER CONTRIBUTIONS" not in text.upper()
    assert "EMPLOYER PF" not in text.upper()
    assert "EXAMPLE CORP INDIA PVT LTD" in text


def test_reconciliation_pass_and_fail():
    r1 = _make_record("E1", "A", "50000.00", "5000.00", "45000.00")
    r2 = _make_record("E2", "B", "60000.00", "6000.00", "54000.00")

    ok = reconcile_batch(
        excel_records=[r1, r2],
        generated_items=[
            {"pdf_validated": True, "gross_amount": "50000.00", "total_deductions": "5000.00", "net_amount": "45000.00"},
            {"pdf_validated": True, "gross_amount": "60000.00", "total_deductions": "6000.00", "net_amount": "54000.00"},
        ],
        failed_employees=[],
    )
    assert ok.passed is True
    assert ok.generated_pdf_count == 2
    assert ok.excel_net_total == "99000.00"
    assert ok.net_diff == "0.00"

    bad = reconcile_batch(
        excel_records=[r1, r2],
        generated_items=[
            {"pdf_validated": True, "gross_amount": "50000.00", "total_deductions": "5000.00", "net_amount": "44000.00"},
        ],
        failed_employees=[{"excel_row_number": 3, "error": "PDF failed"}],
    )
    assert bad.passed is False
    assert len(bad.discrepancies) >= 2


def test_merge_pdfs_creates_valid_combined_document():
    p1 = generate_payslip_pdf(_make_record("EMP101", "Alice", "50000.00", "5000.00", "45000.00"), {"name": "Co"}, "May", 2026)
    p2 = generate_payslip_pdf(_make_record("EMP102", "Bob", "60000.00", "6000.00", "54000.00"), {"name": "Co"}, "May", 2026)
    combined = merge_pdfs([p1, p2])
    valid, pages, err = validate_pdf_bytes(combined)
    assert valid is True, err
    assert pages == 2
    reader = PdfReader(io.BytesIO(combined))
    assert "EMP101" in reader.pages[0].extract_text()
    assert "EMP102" in reader.pages[1].extract_text()
