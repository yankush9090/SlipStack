import io

import openpyxl
import pytest

from services.excel_parser import (
    generate_sample_template_xlsx,
    list_sheets,
    parse_spreadsheet,
)


def _make_xlsx(sheets: dict[str, list[list]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_parse_standard_xlsx_with_title_banner_and_empty_rows():
    data = _make_xlsx({
        "Salary Sheet": [
            ["ACME TECHNOLOGIES PVT LTD"],
            ["Monthly Payroll - April 2026"],
            [],
            ["Employee ID", "Employee Name", "Basic Salary", "HRA", "Net Salary"],
            ["EMP001", "Aarav Sharma", 30000, 15000, 45000],
            [None, None, None, None, None],
            ["EMP002", "Priya Nair", 40000, 20000, 60000],
        ]
    })
    sheet = parse_spreadsheet(data, "april.xlsx")
    assert sheet.sheet_name == "Salary Sheet"
    assert sheet.header_row_number == 4
    assert len(sheet.rows) == 2
    assert sheet.skipped_empty_rows == 1
    assert sheet.rows[0].excel_row_number == 5
    assert sheet.rows[1].excel_row_number == 7
    assert sheet.column_letters["Employee Name"] == "B"


def test_parse_csv_utf8_bom_and_semicolon():
    csv_text = "Employee ID;Employee Name;Basic;Net Pay\nEMP10;Rohan Verma;25000;25000\n\nEMP11;Meera Iyer;30000;30000\n"
    data = csv_text.encode("utf-8-sig")
    sheet = parse_spreadsheet(data, "payroll.csv")
    assert sheet.sheet_name == "CSV"
    assert sheet.header_row_number == 1
    assert len(sheet.rows) == 2
    assert sheet.skipped_empty_rows == 1
    assert sheet.rows[0].raw_cells["Employee Name"] == "Rohan Verma"


def test_multiple_sheets_selection():
    data = _make_xlsx({
        "Summary": [["Total", 100000]],
        "Payroll_May": [
            ["Emp Code", "Staff Name", "Basic", "Net Pay"],
            ["E01", "Kiran Rao", 50000, 50000],
        ],
    })
    assert list_sheets(data, ".xlsx") == ["Summary", "Payroll_May"]
    sheet = parse_spreadsheet(data, "multi.xlsx", sheet_name="Payroll_May")
    assert sheet.sheet_name == "Payroll_May"
    assert len(sheet.rows) == 1
    assert sheet.rows[0].raw_cells["Staff Name"] == "Kiran Rao"


def test_formula_without_cached_value_is_flagged_not_zero():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Employee ID", "Employee Name", "Basic", "HRA", "Gross Earnings"])
    ws.append(["EMP001", "Test User", 10000, 5000, "=C2+D2"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()

    sheet = parse_spreadsheet(buf.getvalue(), "formulas.xlsx")
    assert sheet.formula_summary["total"] == 1
    assert sheet.formula_summary["uncached"] == 1
    finfo = sheet.rows[0].formula_cells["Gross Earnings"]
    assert finfo.has_cached_value is False
    assert finfo.formula == "=C2+D2"
    # MUST be None, never 0
    assert sheet.rows[0].raw_cells["Gross Earnings"] is None


def test_duplicate_headers_are_disambiguated():
    data = _make_xlsx({
        "Sheet1": [
            ["Employee ID", "Employee Name", "Bonus", "Bonus"],
            ["E1", "Alice", 1000, 2000],
        ]
    })
    sheet = parse_spreadsheet(data, "dup.xlsx")
    assert sheet.headers == ["Employee ID", "Employee Name", "Bonus", "Bonus (2)"]


def test_large_file_parsing():
    rows = [["Employee ID", "Employee Name", "Basic", "HRA", "Net Pay"]]
    for i in range(1, 301):
        rows.append([f"EMP{i:04d}", f"Employee {i}", 30000 + i, 10000, 40000 + i])
    data = _make_xlsx({"Payroll": rows})
    sheet = parse_spreadsheet(data, "large.xlsx")
    assert len(sheet.rows) == 300


def test_generate_sample_template_xlsx_is_parseable():
    tpl = generate_sample_template_xlsx()
    sheet = parse_spreadsheet(tpl, "SlipStack_Payroll_Template.xlsx")
    assert "Employee ID" in sheet.headers
    assert "Net Salary" in sheet.headers
    assert len(sheet.rows) == 1
