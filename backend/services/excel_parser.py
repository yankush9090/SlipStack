import csv
import datetime
import io
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from schemas.payroll import FormulaCellInfo, ParsedRow, ParsedSheet

try:
    import xlrd
except ImportError:  # pragma: no cover
    xlrd = None

EXCEL_ERROR_TOKENS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}

HEADER_KEYWORDS = {
    "employee name",
    "emp name",
    "staff name",
    "full name",
    "emp id",
    "emp code",
    "employee id",
    "employee code",
    "employee no",
    "employee number",
    "staff id",
    "basic",
    "basic salary",
    "hra",
    "house rent allowance",
    "gross",
    "gross salary",
    "gross total",
    "net pay",
    "net salary",
    "take home",
    "deduction",
    "total deduction",
    "total deductions",
    "designation",
    "department",
    "uan",
    "uan no",
    "pf no",
    "bank name",
    "account no",
    "esic no",
}


def _normalize_cell_text(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip().lower()
    s = re.sub(r"[\._\-/]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _is_row_empty(values: List[Any]) -> bool:
    for v in values:
        if v is None:
            continue
        if isinstance(v, str) and v.strip() == "":
            continue
        return False
    return True


def _serialize_cell_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, float):
        if val.is_integer():
            return int(val)
        return val
    if isinstance(val, str):
        stripped = val.strip()
        return stripped if stripped != "" else None
    return val


def _make_unique_headers(raw_headers: List[Any]) -> Tuple[List[str], Dict[int, str]]:
    """Build clean unique header names for non-empty columns and map 0-based col idx -> header."""
    seen: Dict[str, int] = {}
    headers: List[str] = []
    idx_to_header: Dict[int, str] = {}

    for col_idx, raw in enumerate(raw_headers):
        col_letter = get_column_letter(col_idx + 1)
        if raw is None or str(raw).strip() == "":
            continue
        base = re.sub(r"\s+", " ", str(raw).strip())
        if base.lower().startswith("unnamed:"):
            continue
        count = seen.get(base.lower(), 0)
        seen[base.lower()] = count + 1
        header = base if count == 0 else f"{base} ({count + 1})"
        headers.append(header)
        idx_to_header[col_idx] = header

    return headers, idx_to_header


def detect_header_row_index(rows: List[List[Any]], max_scan_rows: int = 25) -> int:
    """Return the 0-based index of the most likely payroll header row."""
    best_idx = 0
    best_score = -1

    for idx, row in enumerate(rows[:max_scan_rows]):
        if _is_row_empty(row):
            continue
        non_empty = [c for c in row if c is not None and str(c).strip() != ""]
        if len(non_empty) < 2:
            continue

        score = 0
        string_cells = 0
        for cell in non_empty:
            if isinstance(cell, str):
                string_cells += 1
            norm = _normalize_cell_text(cell)
            if not norm:
                continue
            if norm in HEADER_KEYWORDS:
                score += 10
            elif any(kw in norm for kw in ("employee", "emp ", "basic", "hra", "gross", "net pay", "net sal", "deduct", "uan", "pf ", "esi", "bank", "designat", "depart")):
                score += 5
        # Prefer rows with multiple text headers over merged banner/title rows
        score += min(string_cells, 10)
        if score > best_score:
            best_score = score
            best_idx = idx

    return best_idx


def list_sheets(content: bytes, ext: str) -> List[str]:
    ext = ext.lower()
    if ext == ".csv":
        return ["CSV"]
    if ext == ".xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    if ext == ".xls":
        if xlrd is None:
            raise ValueError("Legacy .xls support requires 'xlrd' to be installed")
        wb = xlrd.open_workbook(file_contents=content)
        return list(wb.sheet_names())
    raise ValueError(f"Unsupported file extension: {ext}")


def _decode_csv_bytes(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode CSV file text encoding")


def _parse_csv(
    content: bytes,
    header_row_override: Optional[int] = None,
) -> ParsedSheet:
    text = _decode_csv_bytes(content)
    if not text.strip():
        raise ValueError("CSV file is empty")

    # Detect delimiter safely
    sample = text[:8192]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    all_rows: List[List[Any]] = list(reader)
    if not all_rows:
        raise ValueError("CSV file contains no rows")

    header_idx = (
        max(0, header_row_override - 1)
        if header_row_override is not None
        else detect_header_row_index(all_rows)
    )
    if header_idx >= len(all_rows):
        raise ValueError(f"Specified header row {header_row_override} exceeds row count ({len(all_rows)})")

    headers, idx_to_header = _make_unique_headers(all_rows[header_idx])
    if not headers:
        raise ValueError("No column headers found in CSV file")

    column_letters = {
        header: get_column_letter(col_idx + 1)
        for col_idx, header in idx_to_header.items()
    }

    parsed_rows: List[ParsedRow] = []
    skipped_empty = 0
    for row_idx in range(header_idx + 1, len(all_rows)):
        row_vals = all_rows[row_idx]
        if _is_row_empty(row_vals):
            skipped_empty += 1
            continue
        raw_cells: Dict[str, Any] = {}
        for col_idx, header in idx_to_header.items():
            val = row_vals[col_idx] if col_idx < len(row_vals) else None
            raw_cells[header] = _serialize_cell_value(val)
        parsed_rows.append(
            ParsedRow(
                excel_row_number=row_idx + 1,
                raw_cells=raw_cells,
                formula_cells={},
            )
        )

    return ParsedSheet(
        sheet_name="CSV",
        header_row_number=header_idx + 1,
        headers=headers,
        column_letters=column_letters,
        rows=parsed_rows,
        total_raw_rows=len(all_rows) - header_idx - 1,
        skipped_empty_rows=skipped_empty,
        sample_rows=[r.raw_cells for r in parsed_rows[:5]],
        formula_summary={"total": 0, "cached": 0, "uncached": 0, "errors": 0},
    )


def _parse_xlsx(
    content: bytes,
    sheet_name: Optional[str] = None,
    header_row_override: Optional[int] = None,
) -> ParsedSheet:
    wb_formula = openpyxl.load_workbook(io.BytesIO(content), data_only=False)
    wb_value = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    try:
        available = wb_formula.sheetnames
        if not available:
            raise ValueError("Workbook contains no worksheets")
        target_name = sheet_name if sheet_name and sheet_name in available else available[0]
        if sheet_name and sheet_name not in available:
            raise ValueError(f"Worksheet '{sheet_name}' not found. Available: {', '.join(available)}")

        ws_f = wb_formula[target_name]
        ws_v = wb_value[target_name]

        max_row = ws_v.max_row or 0
        max_col = ws_v.max_column or 0
        if max_row == 0 or max_col == 0:
            raise ValueError(f"Worksheet '{target_name}' is empty")

        # Read value rows for header detection (using cached values; fallback to formula text if header is string)
        value_matrix: List[List[Any]] = []
        formula_matrix: List[List[Any]] = []
        for r in range(1, max_row + 1):
            v_row = [ws_v.cell(row=r, column=c).value for c in range(1, max_col + 1)]
            f_row = [ws_f.cell(row=r, column=c).value for c in range(1, max_col + 1)]
            value_matrix.append(v_row)
            formula_matrix.append(f_row)

        header_idx = (
            max(0, header_row_override - 1)
            if header_row_override is not None
            else detect_header_row_index(value_matrix)
        )
        if header_idx >= len(value_matrix):
            raise ValueError(f"Header row {header_row_override} exceeds worksheet row count ({max_row})")

        # Prefer value row for header labels; if None, use formula row if it isn't a formula
        raw_header_row = [
            value_matrix[header_idx][c]
            if value_matrix[header_idx][c] is not None
            else (
                formula_matrix[header_idx][c]
                if not (isinstance(formula_matrix[header_idx][c], str) and formula_matrix[header_idx][c].startswith("="))
                else None
            )
            for c in range(max_col)
        ]

        headers, idx_to_header = _make_unique_headers(raw_header_row)
        if not headers:
            raise ValueError(f"No column headers detected in worksheet '{target_name}'")

        column_letters = {
            header: get_column_letter(col_idx + 1)
            for col_idx, header in idx_to_header.items()
        }

        parsed_rows: List[ParsedRow] = []
        skipped_empty = 0
        formula_counts = {"total": 0, "cached": 0, "uncached": 0, "errors": 0}

        for r_idx in range(header_idx + 1, len(value_matrix)):
            excel_row = r_idx + 1
            v_row = value_matrix[r_idx]
            f_row = formula_matrix[r_idx]

            # A row with uncached formulas is NOT empty!
            relevant_cols = list(idx_to_header.keys())
            row_has_content = any(
                (v_row[c] is not None and str(v_row[c]).strip() != "")
                or (f_row[c] is not None and str(f_row[c]).strip() != "")
                for c in relevant_cols
            )
            if not row_has_content:
                skipped_empty += 1
                continue

            raw_cells: Dict[str, Any] = {}
            formula_cells: Dict[str, FormulaCellInfo] = {}

            for c_idx, header in idx_to_header.items():
                v_val = v_row[c_idx]
                f_val = f_row[c_idx]
                col_letter = get_column_letter(c_idx + 1)

                if isinstance(f_val, str) and f_val.startswith("="):
                    formula_counts["total"] += 1
                    err_token = (
                        v_val.strip().upper()
                        if isinstance(v_val, str) and v_val.strip().upper() in EXCEL_ERROR_TOKENS
                        else None
                    )
                    has_cached = v_val is not None and err_token is None
                    if err_token:
                        formula_counts["errors"] += 1
                    elif has_cached:
                        formula_counts["cached"] += 1
                    else:
                        formula_counts["uncached"] += 1

                    formula_cells[header] = FormulaCellInfo(
                        formula=f_val,
                        has_cached_value=has_cached,
                        cached_value=_serialize_cell_value(v_val) if has_cached else None,
                        error_token=err_token,
                        column_letter=col_letter,
                        excel_row_number=excel_row,
                        header=header,
                    )
                    # NEVER substitute 0 for unresolved formulas
                    raw_cells[header] = _serialize_cell_value(v_val) if has_cached else None
                else:
                    raw_cells[header] = _serialize_cell_value(v_val)

            parsed_rows.append(
                ParsedRow(
                    excel_row_number=excel_row,
                    raw_cells=raw_cells,
                    formula_cells=formula_cells,
                )
            )

        return ParsedSheet(
            sheet_name=target_name,
            header_row_number=header_idx + 1,
            headers=headers,
            column_letters=column_letters,
            rows=parsed_rows,
            total_raw_rows=len(value_matrix) - header_idx - 1,
            skipped_empty_rows=skipped_empty,
            sample_rows=[r.raw_cells for r in parsed_rows[:5]],
            formula_summary=formula_counts,
        )
    finally:
        wb_formula.close()
        wb_value.close()


def _parse_xls(
    content: bytes,
    sheet_name: Optional[str] = None,
    header_row_override: Optional[int] = None,
) -> ParsedSheet:
    if xlrd is None:
        raise ValueError("Legacy .xls parsing requires 'xlrd' to be installed")

    wb = xlrd.open_workbook(file_contents=content)
    available = wb.sheet_names()
    if not available:
        raise ValueError("Workbook contains no worksheets")
    target_name = sheet_name if sheet_name and sheet_name in available else available[0]
    if sheet_name and sheet_name not in available:
        raise ValueError(f"Worksheet '{sheet_name}' not found. Available: {', '.join(available)}")

    sheet = wb.sheet_by_name(target_name)
    if sheet.nrows == 0 or sheet.ncols == 0:
        raise ValueError(f"Worksheet '{target_name}' is empty")

    matrix: List[List[Any]] = []
    for r in range(sheet.nrows):
        row_vals: List[Any] = []
        for c in range(sheet.ncols):
            cell = sheet.cell(r, c)
            if cell.ctype == xlrd.XL_CELL_DATE:
                dt = xlrd.xldate_as_datetime(cell.value, wb.datemode)
                row_vals.append(dt.strftime("%Y-%m-%d"))
            elif cell.ctype == xlrd.XL_CELL_ERROR:
                row_vals.append("#ERROR!")
            elif cell.ctype == xlrd.XL_CELL_EMPTY:
                row_vals.append(None)
            elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                row_vals.append(bool(cell.value))
            else:
                row_vals.append(cell.value)
        matrix.append(row_vals)

    header_idx = (
        max(0, header_row_override - 1)
        if header_row_override is not None
        else detect_header_row_index(matrix)
    )
    if header_idx >= len(matrix):
        raise ValueError(f"Header row {header_row_override} exceeds worksheet row count ({sheet.nrows})")

    headers, idx_to_header = _make_unique_headers(matrix[header_idx])
    if not headers:
        raise ValueError(f"No column headers detected in worksheet '{target_name}'")

    column_letters = {
        header: get_column_letter(col_idx + 1)
        for col_idx, header in idx_to_header.items()
    }

    parsed_rows: List[ParsedRow] = []
    skipped_empty = 0
    for r_idx in range(header_idx + 1, len(matrix)):
        row_vals = matrix[r_idx]
        if _is_row_empty(row_vals):
            skipped_empty += 1
            continue
        raw_cells = {
            header: _serialize_cell_value(row_vals[c_idx])
            for c_idx, header in idx_to_header.items()
        }
        parsed_rows.append(
            ParsedRow(
                excel_row_number=r_idx + 1,
                raw_cells=raw_cells,
                formula_cells={},
            )
        )

    return ParsedSheet(
        sheet_name=target_name,
        header_row_number=header_idx + 1,
        headers=headers,
        column_letters=column_letters,
        rows=parsed_rows,
        total_raw_rows=len(matrix) - header_idx - 1,
        skipped_empty_rows=skipped_empty,
        sample_rows=[r.raw_cells for r in parsed_rows[:5]],
        formula_summary={"total": 0, "cached": 0, "uncached": 0, "errors": 0},
    )


def parse_spreadsheet(
    content: bytes,
    filename: str,
    sheet_name: Optional[str] = None,
    header_row_override: Optional[int] = None,
) -> ParsedSheet:
    """Parse .xlsx, .xls, or .csv bytes into a structured ParsedSheet preserving row/column provenance."""
    lower = (filename or "").lower()
    if lower.endswith(".csv"):
        return _parse_csv(content, header_row_override=header_row_override)
    if lower.endswith(".xlsx"):
        return _parse_xlsx(content, sheet_name=sheet_name, header_row_override=header_row_override)
    if lower.endswith(".xls"):
        return _parse_xls(content, sheet_name=sheet_name, header_row_override=header_row_override)
    raise ValueError("Unsupported file format. Please upload .xlsx, .xls, or .csv")


def generate_sample_template_xlsx() -> bytes:
    """Generate a clean, professional SlipStack payroll Excel template."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Payroll"

    columns = [
        "Employee ID", "Employee Name", "Designation", "Department", "Location",
        "Date of Joining", "Month-Year", "Working Days", "Days Present", "Loss of Pay",
        "Bank Name", "Bank Account No", "IFSC Code", "PAN", "UAN", "PF No", "ESIC No",
        "Basic Salary", "HRA", "Conveyance", "Special Allowance", "Medical Allowance",
        "LTA", "Bonus", "Overtime", "Other Earnings",
        "Provident Fund", "ESI", "Professional Tax", "TDS / Income Tax",
        "Gratuity", "Advance", "Insurance", "Other Deductions",
        "Employer PF", "Employer ESI",
        "Gross Earnings", "Total Deductions", "Net Salary",
    ]
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)

    ws.append(columns)
    for col_idx in range(1, len(columns) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = max(14, len(columns[col_idx - 1]) + 4)

    ws.append([
        "EMP001", "Aarav Sharma", "Software Engineer", "Engineering", "Bengaluru",
        "2023-04-01", "April 2026", 30, 30, 0,
        "HDFC Bank", "50100123456789", "HDFC0001234", "ABCDE1234F", "100123456789", "KN/BLR/12345/001", "31001234560000101",
        30000, 15000, 2000, 8000, 1250,
        0, 0, 0, 0,
        1800, 0, 200, 2500,
        0, 0, 500, 0,
        1800, 0,
        56250, 5000, 51250,
    ])
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "C2"

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()
