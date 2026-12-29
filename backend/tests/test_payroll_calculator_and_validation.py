import io
from decimal import Decimal

import openpyxl

from schemas.payroll import CalculationPolicy, ValidationSeverity
from services.column_mapper import map_columns
from services.excel_parser import parse_spreadsheet
from services.payroll_calculator import format_indian_currency, parse_decimal_strict
from services.validation_engine import validate_payroll_sheet


def _make_xlsx_bytes(rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_decimal_strict_parsing_and_indian_formatting():
    val, err = parse_decimal_strict("₹1,23,456.78")
    assert err is None and val == Decimal("123456.78")
    assert format_indian_currency(val) == "1,23,456.78"
    assert format_indian_currency(Decimal("12500000.5")) == "1,25,00,000.50"

    neg, err = parse_decimal_strict("(500.25)")
    assert err is None and neg == Decimal("-500.25")

    bad, err = parse_decimal_strict("not_a_number")
    assert bad is None and err is not None


def test_decimal_precision_no_float_drift():
    rows = [
        ["Employee ID", "Employee Name", "Basic", "HRA", "Conveyance", "PF", "Gross", "Total Deductions", "Net Salary"],
        ["E1", "Asha", "0.10", "0.20", "0.30", "0.10", "0.60", "0.10", "0.50"],
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "dec.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping)
    assert report.error_count == 0
    calc = report.records[0].calculation
    assert calc.calculated_gross == "0.60"
    assert calc.calculated_deductions == "0.10"
    assert calc.calculated_net == "0.50"
    assert calc.net_diff == "0.00"


def test_employer_contributions_separate_and_gratuity_policy():
    rows = [
        ["Employee ID", "Employee Name", "Basic", "PF", "Gratuity", "Employer PF"],
        ["E1", "Vikram", 50000, 1800, 1000, 1800],
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "grat.xlsx")
    mapping = map_columns(sheet.headers)

    # Gratuity as employee deduction
    p_ded = CalculationPolicy(gratuity_treatment="employee_deduction")
    r_ded = validate_payroll_sheet(sheet, mapping, p_ded)
    assert r_ded.records[0].calculation.calculated_deductions == "2800.00"
    assert r_ded.records[0].calculation.calculated_net == "47200.00"
    assert r_ded.records[0].calculation.calculated_employer_contributions == "1800.00"

    # Gratuity as employer contribution (NOT deducted from net salary!)
    p_emp = CalculationPolicy(gratuity_treatment="employer_contribution")
    r_emp = validate_payroll_sheet(sheet, mapping, p_emp)
    assert r_emp.records[0].calculation.calculated_deductions == "1800.00"
    assert r_emp.records[0].calculation.calculated_net == "48200.00"
    assert r_emp.records[0].calculation.calculated_employer_contributions == "2800.00"


def test_salary_mismatch_flags_warning_without_overwriting():
    rows = [
        ["Employee ID", "Employee Name", "Basic", "HRA", "PF", "Net Salary"],
        ["E1", "Neha", 40000, 10000, 1800, 47000],  # calculated net = 48200
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "mismatch.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping, CalculationPolicy(total_source_policy="flag_mismatch"))

    assert report.financial_mismatches == 1
    assert report.requires_warning_ack is True
    assert report.can_approve is True  # no blocking errors, only warning
    calc = report.records[0].calculation
    assert calc.excel_net == "47000.00"
    assert calc.calculated_net == "48200.00"
    assert calc.effective_net == "47000.00"  # NOT silently overwritten!
    assert calc.net_diff == "-1200.00"


def test_duplicate_ids_and_missing_fields_block_approval():
    rows = [
        ["Employee ID", "Employee Name", "Basic"],
        ["E1", "Raj", 30000],
        ["E1", "Raj Duplicate", 30000],
        ["E2", "", 25000],
        ["", "No ID", 20000],
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "dups.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping)

    assert report.can_approve is False
    assert report.duplicate_records == 2
    assert report.missing_fields >= 2
    codes = {i.code for i in report.issues if i.severity == ValidationSeverity.ERROR}
    assert "DUPLICATE_EMPLOYEE_ID" in codes
    assert "MISSING_EMPLOYEE_NAME" in codes
    assert "MISSING_EMPLOYEE_ID" in codes


def test_uncached_formula_blocks_approval():
    rows = [
        ["Employee ID", "Employee Name", "Basic", "HRA", "Gross Earnings"],
        ["E1", "Kavi", 20000, 10000, "=C2+D2"],
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "uncached.xlsx")
    mapping = map_columns(sheet.headers)
    report = validate_payroll_sheet(sheet, mapping)

    assert report.can_approve is False
    assert report.formula_errors == 1
    err = next(i for i in report.issues if i.code == "UNRESOLVED_FORMULA")
    assert err.row_number == 2
    assert err.column == "Gross Earnings"
    assert err.column_letter == "E"


def test_negative_amounts_blocked_by_default_warned_when_allowed():
    rows = [
        ["Employee ID", "Employee Name", "Basic", "Advance"],
        ["E1", "Dev", 30000, -500],
    ]
    sheet = parse_spreadsheet(_make_xlsx_bytes(rows), "neg.xlsx")
    mapping = map_columns(sheet.headers)

    r_block = validate_payroll_sheet(sheet, mapping, CalculationPolicy(allow_negative_amounts=False))
    assert r_block.can_approve is False

    r_allow = validate_payroll_sheet(sheet, mapping, CalculationPolicy(allow_negative_amounts=True))
    assert r_allow.can_approve is True
    assert r_allow.requires_warning_ack is True
