import io
import zipfile

import openpyxl
from pypdf import PdfReader

from schemas.payroll import CalculationPolicy
from services.column_mapper import map_columns
from services.excel_parser import parse_spreadsheet
from services.payroll_service import process_payroll_excel
from services.pdf_service import generate_payslip_pdf, merge_pdfs, validate_pdf_bytes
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


def test_employee_specific_optional_components_and_dynamic_pdfs():
    """
    Tests scenarios 2, 3, 4, 5, 11, 12, 15, 16, 17, 18, 19:
    - Rahul: Basic + HRA + Incentive + Overtime + Conveyance
    - Amit:  Basic + HRA + Overtime + Conveyance (Incentive = NA)
    - Priya: Basic + HRA + Incentive + Conveyance (Overtime = N/A)
    - Sneha: Basic + HRA + Conveyance (Incentive = Not Applicable, Overtime = blank)
    """
    data = _xlsx([
        ["Emp ID", "Employee Name", "Basic Pay", "House Rent Allowance", "Performance Incentive", "OT Amount", "Conveyance", "PF"],
        ["E001", "Rahul", 20000, 8000, 5000, 2000, 1500, 1800],
        ["E002", "Amit", 18000, 7000, "NA", 1000, 1500, 1800],
        ["E003", "Priya", 25000, 10000, 3000, "N/A", 2000, 1800],
        ["E004", "Sneha", 22000, 9000, "Not Applicable", None, 1500, "Not Provided"],
    ])

    sheet = parse_spreadsheet(data, "mixed_components.xlsx")
    mapping = map_columns(sheet.headers)
    assert mapping.mapping["incentive"] == "Performance Incentive"
    assert mapping.mapping["overtime"] == "OT Amount"
    assert mapping.missing_required_fields == []

    report = validate_payroll_sheet(sheet, mapping)
    assert report.can_approve is True
    assert report.error_count == 0
    assert report.total_employees == 4
    assert report.not_applicable_count == 5  # Amit:1, Priya:1, Sneha:3

    by_code = {r.employee_code: r for r in report.records}
    assert set(by_code["E001"].calculation.earnings.keys()) == {"basic", "hra", "incentive", "overtime", "conveyance"}
    assert by_code["E001"].calculation.effective_gross == "36500.00"
    assert by_code["E001"].calculation.effective_net == "34700.00"

    assert set(by_code["E002"].calculation.earnings.keys()) == {"basic", "hra", "overtime", "conveyance"}
    assert by_code["E002"].calculation.effective_gross == "27500.00"
    assert by_code["E002"].calculation.effective_net == "25700.00"

    assert set(by_code["E003"].calculation.earnings.keys()) == {"basic", "hra", "incentive", "conveyance"}
    assert by_code["E003"].calculation.effective_gross == "40000.00"
    assert by_code["E003"].calculation.effective_net == "38200.00"

    assert set(by_code["E004"].calculation.earnings.keys()) == {"basic", "hra", "conveyance"}
    assert by_code["E004"].calculation.effective_gross == "32500.00"
    assert by_code["E004"].calculation.effective_net == "32500.00"

    # Generate individual PDFs & verify dynamic layouts
    pdfs = []
    texts = {}
    for code in ("E001", "E002", "E003", "E004"):
        raw = generate_payslip_pdf(by_code[code], {"name": "Test Co"}, "April", 2026)
        ok, pages, err = validate_pdf_bytes(raw)
        assert ok and pages == 1, err
        pdfs.append(raw)
        texts[code] = PdfReader(io.BytesIO(raw)).pages[0].extract_text()

    # Rahul sees BOTH Incentive & Overtime
    assert "Incentive" in texts["E001"] and "Overtime" in texts["E001"]
    # Amit sees Overtime, NOT Incentive
    assert "Overtime" in texts["E002"] and "Incentive" not in texts["E002"]
    # Priya sees Incentive, NOT Overtime
    assert "Incentive" in texts["E003"] and "Overtime" not in texts["E003"]
    # Sneha sees NEITHER Incentive NOR Overtime
    assert "Incentive" not in texts["E004"] and "Overtime" not in texts["E004"]

    # Combined PDF contains all 4 pages in order
    combined = merge_pdfs(pdfs)
    ok_c, pages_c, _ = validate_pdf_bytes(combined)
    assert ok_c and pages_c == 4

    # ZIP contains all 4 individual PDFs and passes reconciliation
    zip_bytes, recon = process_payroll_excel(data, "mixed_components.xlsx", {"name": "Test Co"}, "April", 2026)
    assert recon["passed"] is True
    assert recon["generated_pdf_count"] == 4
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        assert len(zf.namelist()) == 4


def test_same_components_and_zero_remains_zero():
    """Tests scenarios 1 & 10: all same components, explicit 0 stays in earnings (not NA)."""
    data = _xlsx([
        ["Employee ID", "Employee Name", "Basic", "DA", "HRA", "Bonus"],
        ["E1", "Asha", 30000, 5000, 12000, 0],
        ["E2", "Bala", 30000, 5000, 12000, 2000],
    ])
    sheet = parse_spreadsheet(data, "same.xlsx")
    mapping = map_columns(sheet.headers)
    assert mapping.mapping["da"] == "DA"

    report = validate_payroll_sheet(sheet, mapping)
    assert report.can_approve is True
    asha = report.records[0]
    assert asha.calculation.earnings["bonus"] == "0.00"
    assert "bonus" in asha.calculation.zero_components
    assert "bonus" not in asha.calculation.not_applicable_components


def test_different_column_order_extra_cols_and_missing_optional_cols():
    """Tests scenarios 6, 7, 8, 14."""
    data = _xlsx([
        ["Notes", "Net Salary", "Staff Name", "Staff ID", "Unused Col", "Basic", "ESIC NO"],
        ["ok", 40000, "Kiran", "K01", "xyz", 40000, "31001234560000101"],
    ])
    sheet = parse_spreadsheet(data, "reordered.xlsx")
    mapping = map_columns(sheet.headers)
    assert mapping.mapping["esic_no"] == "ESIC NO"
    assert mapping.mapping["esi"] is None
    report = validate_payroll_sheet(sheet, mapping)
    assert report.can_approve is True
    assert report.auto_mapping_confident is True
    assert report.records[0].calculation.effective_net == "40000.00"


def test_missing_mandatory_columns_and_mandatory_deduction_policy():
    """Tests scenario 9 & mandatory deduction enforcement."""
    data = _xlsx([
        ["Basic", "HRA"],
        [20000, 8000],
    ])
    sheet = parse_spreadsheet(data, "no_id.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping)
    assert report.can_approve is False
    assert report.auto_mapping_confident is False

    data2 = _xlsx([
        ["Employee ID", "Employee Name", "Basic", "PF"],
        ["E1", "Dev", 20000, "NA"],
    ])
    sheet2 = parse_spreadsheet(data2, "mand_ded.xlsx")
    mapping2 = map_columns(sheet2.headers)
    report2 = validate_payroll_sheet(
        sheet2,
        mapping2,
        CalculationPolicy(mandatory_deduction_fields=["provident_fund"]),
    )
    assert report2.can_approve is False
    assert any(i.code == "MISSING_MANDATORY_DEDUCTION" for i in report2.issues)
