import io

import openpyxl
from pypdf import PdfReader

from schemas.payroll import CalculationPolicy
from services.column_mapper import map_columns
from services.excel_parser import parse_spreadsheet
from services.pdf_service import generate_payslip_pdf, validate_pdf_bytes
from services.validation_engine import validate_payroll_sheet


def _xlsx(rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_employee_pf_vs_employer_pf_classification():
    headers = [
        "Employee ID", "Employee Name", "Basic",
        "PF Employee Contribution", "PF Employer Contribution",
    ]
    res = map_columns(headers)
    assert res.mapping["provident_fund"] == "PF Employee Contribution"
    assert res.mapping["employer_pf"] == "PF Employer Contribution"
    assert "PF Employer Contribution" in res.excluded_employer_columns

    buckets = {c.header: c.classification for c in res.column_classifications}
    assert buckets["PF Employee Contribution"] == "employee_deductions"
    assert buckets["PF Employer Contribution"] == "employer_contributions"


def test_employee_esi_vs_employer_esi_and_esic_number():
    headers = [
        "Employee ID", "Employee Name", "ESIC Number",
        "Employee ESI", "Employer ESI",
    ]
    res = map_columns(headers)
    assert res.mapping["esic_no"] == "ESIC Number"
    assert res.mapping["esi"] == "Employee ESI"
    assert res.mapping["employer_esi"] == "Employer ESI"
    assert "Employer ESI" in res.excluded_employer_columns
    assert "ESIC Number" not in res.excluded_employer_columns

    buckets = {c.header: c.classification for c in res.column_classifications}
    assert buckets["ESIC Number"] == "employee_information"
    assert buckets["Employee ESI"] == "employee_deductions"
    assert buckets["Employer ESI"] == "employer_contributions"


def test_employer_gratuity_insurance_lwf_and_generic_excluded():
    headers = [
        "Employee ID", "Employee Name", "Basic",
        "Employer Gratuity", "Employer Insurance", "Employer LWF", "Employer Contribution",
    ]
    res = map_columns(headers)
    for col in ("Employer Gratuity", "Employer Insurance", "Employer LWF", "Employer Contribution"):
        assert col in res.excluded_employer_columns
    assert res.mapping["gratuity"] is None
    assert res.mapping["insurance"] is None
    assert res.mapping["other_deductions"] is None


def test_employer_contributions_do_not_affect_gross_net_or_pdf():
    data = _xlsx([
        [
            "Employee ID", "Employee Name", "Basic", "HRA", "Incentive",
            "Employee PF", "Employee ESI", "Professional Tax", "ESIC Number",
            "Employer PF", "Employer ESI", "Employer Gratuity", "Employer Insurance",
            "Employer LWF", "Employer Contribution",
        ],
        [
            "EMP10", "Riya Patel", 30000, 12000, 5000,
            1800, 350, 200, "31001234560000101",
            1950, 1525, 1442, 999,
            50, 5966,
        ],
    ])
    sheet = parse_spreadsheet(data, "mixed_employer.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping)

    assert report.can_approve is True
    assert report.error_count == 0
    rec = report.records[0]
    # Gross = 30000 + 12000 + 5000 = 47000
    assert rec.calculation.effective_gross == "47000.00"
    # Employee Deductions = 1800 + 350 + 200 = 2350
    assert rec.calculation.effective_deductions == "2350.00"
    # Net = 47000 - 2350 = 44650
    assert rec.calculation.effective_net == "44650.00"
    # Employer contributions strictly kept out of employee totals
    assert "employer_pf" not in rec.calculation.earnings
    assert "employer_pf" not in rec.calculation.deductions
    assert "employer_insurance" not in rec.calculation.deductions
    assert "employer_lwf" not in rec.calculation.deductions
    assert "employer_gratuity" not in rec.calculation.deductions
    assert "employer_contribution" not in rec.calculation.deductions

    # PDF must NOT contain ANY employer contribution label or amount
    pdf_bytes = generate_payslip_pdf(rec, {"name": "Clean Corp"}, "May", 2026)
    ok, pages, err = validate_pdf_bytes(pdf_bytes)
    assert ok and pages == 1, err
    text = PdfReader(io.BytesIO(pdf_bytes)).pages[0].extract_text()
    upper = text.upper()
    assert "EMPLOYER" not in upper
    assert "1,950.00" not in text
    assert "1,525.00" not in text
    assert "1,442.00" not in text
    assert "999.00" not in text
    assert "5,966.00" not in text
    # Employee amounts ARE present
    assert "47,000.00" in text
    assert "2,350.00" in text
    assert "44,650.00" in text
    assert "1,800.00" in text
    assert "350.00" in text
    assert "200.00" in text


def test_unknown_column_excluded_until_approved_and_flagged_if_possible_employer():
    data = _xlsx([
        ["Employee ID", "Employee Name", "Basic", "Mystery Benefit", "Special EDLI Share"],
        ["E1", "Aarav", 25000, 1234, 777],
    ])
    sheet = parse_spreadsheet(data, "unknown_cols.xlsx")
    mapping = map_columns(sheet.headers)

    assert "Mystery Benefit" in mapping.unknown_review_columns
    assert "Special EDLI Share" in mapping.unknown_review_columns
    edli_cls = next(c for c in mapping.column_classifications if c.header == "Special EDLI Share")
    assert edli_cls.classification == "unknown_needs_review"
    assert edli_cls.possible_employer_contribution is True

    report = validate_payroll_sheet(sheet, mapping)
    # Neither unknown column is included in employee totals
    assert report.records[0].calculation.effective_gross == "25000.00"
    assert report.records[0].calculation.effective_net == "25000.00"
    assert any(i.code == "UNKNOWN_POSSIBLE_EMPLOYER_COLUMN" for i in report.issues)


def test_calculator_blocks_employer_header_even_if_forcibly_mapped_as_custom():
    data = _xlsx([
        ["Employee ID", "Employee Name", "Basic", "Company PF Charges"],
        ["E1", "Kavi", 30000, 3600],
    ])
    sheet = parse_spreadsheet(data, "guard.xlsx")
    mapping = map_columns(sheet.headers)
    # Even if someone mistakenly puts an employer-side header in custom_deduction_fields
    policy = CalculationPolicy(custom_deduction_fields=["Company PF Charges"])
    report = validate_payroll_sheet(sheet, mapping, policy)
    assert report.records[0].calculation.effective_deductions == "0.00"
    assert report.records[0].calculation.effective_net == "30000.00"
