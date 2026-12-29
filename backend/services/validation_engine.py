import datetime
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from schemas.payroll import (
    CalculationPolicy,
    ColumnMappingResult,
    ParsedSheet,
    ValidatedEmployeeRecord,
    ValidationIssue,
    ValidationReport,
    ValidationSeverity,
)
from services.column_mapper import DEDUCTION_FIELDS, EARNING_FIELDS
from services.payroll_calculator import calculate_row_payroll, format_decimal

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%Y-%m-%d %H:%M:%S",
)

_ID_TEXT_FIELDS = {
    "employee_id",
    "bank_account_no",
    "uan",
    "pf_no",
    "esic_no",
    "pan",
    "ifsc_code",
}


def _clean_text(val: Any) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    s = str(val).strip()
    if s == "" or s.lower() in {"nan", "none", "null"}:
        return None
    return s


def _normalize_date(val: Any) -> Tuple[Optional[str], Optional[str]]:
    if val is None:
        return None, None
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.strftime("%Y-%m-%d"), None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "na", "n/a", "-"}:
        return None, None
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d"), None
        except ValueError:
            continue
    return s, f"Unrecognized date format: '{s}'"


def _validate_email(val: Optional[str]) -> bool:
    if not val:
        return True
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", val))


def validate_payroll_sheet(
    sheet: ParsedSheet,
    mapping_result: ColumnMappingResult,
    policy: Optional[CalculationPolicy] = None,
) -> ValidationReport:
    """
    Validate an entire parsed payroll sheet before approval or PDF generation.
    Produces ERROR (blocking), WARNING (explicit review/ack required), and INFO items
    with exact Excel row numbers and column names/letters.
    """
    cfg = policy or CalculationPolicy()
    mapping = mapping_result.mapping
    tolerance = cfg.tolerance_decimal()

    report_issues: List[ValidationIssue] = []

    # --- Structural / mapping checks ---
    if not sheet.rows:
        report_issues.append(
            ValidationIssue(
                code="EMPTY_PAYROLL_DATA",
                severity=ValidationSeverity.ERROR,
                message="The selected worksheet contains no employee rows below the header.",
                row_number=sheet.header_row_number,
            )
        )

    for req_field in mapping_result.missing_required_fields:
        report_issues.append(
            ValidationIssue(
                code="MISSING_REQUIRED_MAPPING",
                severity=ValidationSeverity.ERROR,
                field=req_field,
                message=f"Required field '{req_field}' is not mapped to any spreadsheet column.",
            )
        )

    for amb_field in mapping_result.ambiguous_fields:
        if mapping.get(amb_field):
            continue
        entry = next((e for e in mapping_result.entries if e.field == amb_field), None)
        cands = ", ".join(entry.candidates) if entry else ""
        report_issues.append(
            ValidationIssue(
                code="AMBIGUOUS_COLUMN_MAPPING",
                severity=ValidationSeverity.WARNING,
                field=amb_field,
                message=f"Field '{amb_field}' has ambiguous column match ({cands}). Review and map manually if needed.",
            )
        )

    if sheet.skipped_empty_rows > 0:
        report_issues.append(
            ValidationIssue(
                code="EMPTY_ROWS_SKIPPED",
                severity=ValidationSeverity.INFO,
                message=f"Skipped {sheet.skipped_empty_rows} completely empty row(s).",
            )
        )

    if mapping_result.excluded_employer_columns:
        report_issues.append(
            ValidationIssue(
                code="EMPLOYER_CONTRIBUTIONS_EXCLUDED",
                severity=ValidationSeverity.INFO,
                message=(
                    f"Excluded {len(mapping_result.excluded_employer_columns)} employer-side contribution column(s) "
                    "from employee payslip & salary calculations: "
                    + ", ".join(mapping_result.excluded_employer_columns)
                ),
            )
        )

    possible_emp_unknowns = [
        c.header
        for c in mapping_result.column_classifications
        if c.classification == "unknown_needs_review" and c.possible_employer_contribution
    ]
    if possible_emp_unknowns:
        report_issues.append(
            ValidationIssue(
                code="UNKNOWN_POSSIBLE_EMPLOYER_COLUMN",
                severity=ValidationSeverity.WARNING,
                message=(
                    f"{len(possible_emp_unknowns)} unrecognized column(s) may be employer contributions "
                    "and were excluded pending admin review: "
                    + ", ".join(possible_emp_unknowns)
                ),
            )
        )

    non_emp_unknowns = [
        h for h in mapping_result.unknown_review_columns if h not in possible_emp_unknowns
    ]
    if non_emp_unknowns:
        report_issues.append(
            ValidationIssue(
                code="UNMAPPED_EXTRA_COLUMNS",
                severity=ValidationSeverity.INFO,
                message=(
                    f"{len(non_emp_unknowns)} unrecognized/extra column(s) excluded from payslip until classified: "
                    + ", ".join(non_emp_unknowns[:10])
                    + ("..." if len(non_emp_unknowns) > 10 else "")
                ),
            )
        )

    if sheet.formula_summary.get("total", 0) > 0:
        report_issues.append(
            ValidationIssue(
                code="FORMULAS_DETECTED",
                severity=ValidationSeverity.INFO,
                message=(
                    f"Detected {sheet.formula_summary['total']} formula cell(s) "
                    f"({sheet.formula_summary['cached']} cached, "
                    f"{sheet.formula_summary['uncached']} uncached, "
                    f"{sheet.formula_summary['errors']} error)."
                ),
            )
        )

    # Track duplicates across rows
    seen_ids: Dict[str, List[int]] = {}
    seen_signatures: Dict[Tuple[str, str], List[int]] = {}

    records: List[ValidatedEmployeeRecord] = []
    missing_fields_count = 0
    financial_mismatch_count = 0
    formula_error_count = 0
    not_applicable_total = 0

    total_gross = Decimal("0")
    total_ded = Decimal("0")
    total_net = Decimal("0")
    total_emp_contrib = Decimal("0")

    for row in sheet.rows:
        row_issues: List[ValidationIssue] = []
        row_num = row.excel_row_number

        # 1. Extract normalized employee fields
        norm_data: Dict[str, Any] = {}
        for field_name, header in mapping.items():
            if not header:
                continue
            val = row.raw_cells.get(header)
            if field_name == "date_of_joining":
                date_str, date_err = _normalize_date(val)
                norm_data[field_name] = date_str
                if date_err:
                    row_issues.append(
                        ValidationIssue(
                            code="INVALID_DATE",
                            severity=ValidationSeverity.WARNING,
                            field=field_name,
                            column=header,
                            column_letter=sheet.column_letters.get(header),
                            row_number=row_num,
                            value=str(val),
                            message=date_err,
                        )
                    )
            elif field_name in _ID_TEXT_FIELDS:
                norm_data[field_name] = _clean_text(val)
            else:
                norm_data[field_name] = _clean_text(val) if isinstance(val, str) or val is None else val

        emp_name = _clean_text(norm_data.get("employee_name"))
        emp_code = _clean_text(norm_data.get("employee_id"))

        # Check formula issues on non-monetary columns too (e.g. employee name/id formulas)
        mapped_headers = {h for h in mapping.values() if h}
        for header, finfo in row.formula_cells.items():
            if header not in mapped_headers:
                continue
            # Monetary formula errors are reported by payroll_calculator below
            if finfo.error_token:
                continue
            if finfo.has_cached_value:
                row_issues.append(
                    ValidationIssue(
                        code="FORMULA_CACHED_VALUE_USED",
                        severity=ValidationSeverity.INFO,
                        column=header,
                        column_letter=finfo.column_letter,
                        row_number=row_num,
                        employee_code=emp_code,
                        value=str(finfo.cached_value),
                        message=f"Used cached value for formula {finfo.formula}.",
                    )
                )

        # 2. Employee identity checks
        if not emp_name:
            missing_fields_count += 1
            row_issues.append(
                ValidationIssue(
                    code="MISSING_EMPLOYEE_NAME",
                    severity=ValidationSeverity.ERROR,
                    field="employee_name",
                    column=mapping.get("employee_name"),
                    column_letter=sheet.column_letters.get(mapping.get("employee_name") or ""),
                    row_number=row_num,
                    employee_code=emp_code,
                    message="Employee Name is required and cannot be blank.",
                )
            )

        if not emp_code:
            missing_fields_count += 1
            row_issues.append(
                ValidationIssue(
                    code="MISSING_EMPLOYEE_ID",
                    severity=ValidationSeverity.ERROR if cfg.require_employee_id else ValidationSeverity.WARNING,
                    field="employee_id",
                    column=mapping.get("employee_id"),
                    column_letter=sheet.column_letters.get(mapping.get("employee_id") or ""),
                    row_number=row_num,
                    message=(
                        "Employee ID is required by company configuration."
                        if cfg.require_employee_id
                        else "Employee ID is missing; consider providing one to prevent duplicate records."
                    ),
                )
            )
        else:
            seen_ids.setdefault(emp_code.lower(), []).append(row_num)

        if emp_name:
            sig = (emp_name.lower(), str(norm_data.get("designation") or "").lower())
            seen_signatures.setdefault(sig, []).append(row_num)

        if norm_data.get("email") and not _validate_email(str(norm_data["email"])):
            row_issues.append(
                ValidationIssue(
                    code="INVALID_EMAIL",
                    severity=ValidationSeverity.WARNING,
                    field="email",
                    column=mapping.get("email"),
                    column_letter=sheet.column_letters.get(mapping.get("email") or ""),
                    row_number=row_num,
                    employee_code=emp_code,
                    value=str(norm_data["email"]),
                    message=f"Invalid email format: '{norm_data['email']}'.",
                )
            )

        # 3. Formula checks on non-monetary mapped employee fields
        for field_name in ("employee_name", "employee_id", "designation", "department", "date_of_joining"):
            hdr = mapping.get(field_name)
            if not hdr:
                continue
            finfo = row.formula_cells.get(hdr)
            if finfo and (finfo.error_token or not finfo.has_cached_value):
                formula_error_count += 1
                row_issues.append(
                    ValidationIssue(
                        code="UNRESOLVED_FORMULA",
                        severity=ValidationSeverity.ERROR,
                        field=field_name,
                        column=hdr,
                        column_letter=finfo.column_letter,
                        row_number=row_num,
                        employee_code=emp_code,
                        value=finfo.formula,
                        message=(
                            f"Formula error {finfo.error_token} in '{hdr}' ({finfo.formula})."
                            if finfo.error_token
                            else f"Formula '{finfo.formula}' in '{hdr}' has no cached value."
                        ),
                    )
                )

        # 4. Financial calculations & parse/formula error reporting
        breakdown, parse_errors = calculate_row_payroll(row, mapping, cfg)
        not_applicable_total += len(breakdown.not_applicable_components)

        for miss_ded in breakdown.missing_deduction_components:
            hdr = mapping.get(miss_ded, miss_ded)
            row_issues.append(
                ValidationIssue(
                    code="MISSING_MANDATORY_DEDUCTION",
                    severity=ValidationSeverity.ERROR if not cfg.allow_na_deductions or miss_ded.lower() in {f.lower() for f in cfg.mandatory_deduction_fields} else ValidationSeverity.WARNING,
                    field=miss_ded,
                    column=hdr,
                    column_letter=sheet.column_letters.get(hdr or ""),
                    row_number=row_num,
                    employee_code=emp_code,
                    message=f"Required deduction '{miss_ded}' is missing or NA.",
                )
            )

        for key, (hdr, err_msg) in parse_errors.items():
            is_formula = "formula" in err_msg.lower()
            if is_formula:
                formula_error_count += 1
            row_issues.append(
                ValidationIssue(
                    code="UNRESOLVED_FORMULA" if is_formula else "INVALID_NUMERIC_VALUE",
                    severity=ValidationSeverity.ERROR,
                    field=key,
                    column=hdr,
                    column_letter=sheet.column_letters.get(hdr),
                    row_number=row_num,
                    employee_code=emp_code,
                    value=str(row.raw_cells.get(hdr)),
                    message=err_msg,
                )
            )

        # 5. Negative amount checks
        for section_name, section_map in (
            ("earning", breakdown.earnings),
            ("deduction", breakdown.deductions),
        ):
            for f_key, amt_str in section_map.items():
                amt = Decimal(amt_str)
                if amt < 0:
                    hdr = mapping.get(f_key, f_key)
                    row_issues.append(
                        ValidationIssue(
                            code="NEGATIVE_AMOUNT",
                            severity=ValidationSeverity.WARNING if cfg.allow_negative_amounts else ValidationSeverity.ERROR,
                            field=f_key,
                            column=hdr,
                            column_letter=sheet.column_letters.get(hdr or ""),
                            row_number=row_num,
                            employee_code=emp_code,
                            value=amt_str,
                            message=f"Negative {section_name} amount ({amt_str}) found for '{hdr}'.",
                        )
                    )

        # 6. Total mismatch checks (Gross / Deductions / Net)
        for label, diff_str, excel_val, calc_val, field_key in (
            ("Gross Earnings", breakdown.gross_diff, breakdown.excel_gross, breakdown.calculated_gross, "gross_earnings"),
            ("Total Deductions", breakdown.deductions_diff, breakdown.excel_deductions, breakdown.calculated_deductions, "total_deductions"),
            ("Net Salary", breakdown.net_diff, breakdown.excel_net, breakdown.calculated_net, "net_salary"),
        ):
            if diff_str is None:
                continue
            diff_dec = abs(Decimal(diff_str))
            if diff_dec > tolerance:
                financial_mismatch_count += 1
                hdr = mapping.get(field_key, label)
                row_issues.append(
                    ValidationIssue(
                        code=f"{field_key.upper()}_MISMATCH",
                        severity=ValidationSeverity.WARNING,
                        field=field_key,
                        column=hdr,
                        column_letter=sheet.column_letters.get(hdr or ""),
                        row_number=row_num,
                        employee_code=emp_code,
                        value=f"Excel={excel_val}, Calculated={calc_val}",
                        message=(
                            f"{label} mismatch: Excel value ({excel_val}) differs from "
                            f"calculated value ({calc_val}) by {diff_str}."
                        ),
                    )
                )

        eff_net_dec = Decimal(breakdown.effective_net)
        if eff_net_dec < 0:
            row_issues.append(
                ValidationIssue(
                    code="NEGATIVE_NET_SALARY",
                    severity=ValidationSeverity.WARNING if cfg.allow_negative_amounts else ValidationSeverity.ERROR,
                    field="net_salary",
                    column=mapping.get("net_salary"),
                    column_letter=sheet.column_letters.get(mapping.get("net_salary") or ""),
                    row_number=row_num,
                    employee_code=emp_code,
                    value=breakdown.effective_net,
                    message=f"Net salary is negative ({breakdown.effective_net}).",
                )
            )
        elif eff_net_dec == 0 and Decimal(breakdown.effective_gross) == 0:
            row_issues.append(
                ValidationIssue(
                    code="ZERO_SALARY",
                    severity=ValidationSeverity.WARNING,
                    field="net_salary",
                    row_number=row_num,
                    employee_code=emp_code,
                    value="0.00",
                    message="Employee has zero gross and zero net salary.",
                )
            )

        # Accumulate batch totals
        total_gross += Decimal(breakdown.effective_gross)
        total_ded += Decimal(breakdown.effective_deductions)
        total_net += eff_net_dec
        total_emp_contrib += Decimal(breakdown.calculated_employer_contributions)

        row_status = "valid"
        if any(i.severity == ValidationSeverity.ERROR for i in row_issues):
            row_status = "error"
        elif any(i.severity == ValidationSeverity.WARNING for i in row_issues):
            row_status = "warning"

        records.append(
            ValidatedEmployeeRecord(
                excel_row_number=row_num,
                employee_code=emp_code,
                employee_name=emp_name,
                normalized_data=norm_data,
                raw_data=row.raw_cells,
                calculation=breakdown,
                status=row_status,  # type: ignore[arg-type]
                issues=row_issues,
            )
        )

    # --- Duplicate ID & duplicate record detection ---
    duplicate_records = 0
    row_lookup = {rec.excel_row_number: rec for rec in records}

    for code_lower, row_nums in seen_ids.items():
        if len(row_nums) > 1:
            duplicate_records += len(row_nums)
            rows_str = ", ".join(str(r) for r in row_nums)
            for rn in row_nums:
                rec = row_lookup[rn]
                issue = ValidationIssue(
                    code="DUPLICATE_EMPLOYEE_ID",
                    severity=ValidationSeverity.ERROR,
                    field="employee_id",
                    column=mapping.get("employee_id"),
                    column_letter=sheet.column_letters.get(mapping.get("employee_id") or ""),
                    row_number=rn,
                    employee_code=rec.employee_code,
                    value=rec.employee_code,
                    message=f"Duplicate Employee ID '{rec.employee_code}' appears on rows: {rows_str}.",
                )
                rec.issues.append(issue)
                rec.status = "error"

    for (name_lower, desig_lower), row_nums in seen_signatures.items():
        if len(row_nums) > 1:
            # Skip if already flagged as duplicate employee_id
            codes = {row_lookup[rn].employee_code for rn in row_nums}
            if len(codes) == 1 and None not in codes:
                continue
            rows_str = ", ".join(str(r) for r in row_nums)
            for rn in row_nums:
                rec = row_lookup[rn]
                issue = ValidationIssue(
                    code="POSSIBLE_DUPLICATE_EMPLOYEE",
                    severity=ValidationSeverity.WARNING,
                    field="employee_name",
                    column=mapping.get("employee_name"),
                    column_letter=sheet.column_letters.get(mapping.get("employee_name") or ""),
                    row_number=rn,
                    employee_code=rec.employee_code,
                    value=rec.employee_name,
                    message=f"Possible duplicate employee record '{rec.employee_name}' on rows: {rows_str}.",
                )
                rec.issues.append(issue)
                if rec.status == "valid":
                    rec.status = "warning"

    # Flatten all issues
    all_issues = list(report_issues)
    for rec in records:
        all_issues.extend(rec.issues)

    error_count = sum(1 for i in all_issues if i.severity == ValidationSeverity.ERROR)
    warning_count = sum(1 for i in all_issues if i.severity == ValidationSeverity.WARNING)
    info_count = sum(1 for i in all_issues if i.severity == ValidationSeverity.INFO)

    valid_emp = sum(1 for r in records if r.status == "valid")
    warning_emp = sum(1 for r in records if r.status == "warning")
    invalid_emp = sum(1 for r in records if r.status == "error")

    detected_earning_cols = [
        hdr for f, hdr in mapping.items() if hdr and f in EARNING_FIELDS
    ]
    detected_deduction_cols = [
        hdr for f, hdr in mapping.items() if hdr and f in DEDUCTION_FIELDS
    ]
    auto_mapping_confident = (
        len(mapping_result.missing_required_fields) == 0
        and len(mapping_result.ambiguous_fields) == 0
    )

    dp = cfg.decimal_places
    return ValidationReport(
        total_employees=len(records),
        valid_employees=valid_emp,
        warning_employees=warning_emp,
        invalid_employees=invalid_emp,
        duplicate_records=duplicate_records,
        missing_fields=missing_fields_count,
        financial_mismatches=financial_mismatch_count,
        formula_errors=formula_error_count,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        total_gross=format_decimal(total_gross, dp),
        total_deductions=format_decimal(total_ded, dp),
        total_net=format_decimal(total_net, dp),
        total_employer_contributions=format_decimal(total_emp_contrib, dp),
        can_approve=(error_count == 0 and len(records) > 0),
        requires_warning_ack=(warning_count > 0),
        auto_mapping_confident=auto_mapping_confident,
        detected_earning_columns=detected_earning_cols,
        detected_deduction_columns=detected_deduction_cols,
        excluded_employer_columns=mapping_result.excluded_employer_columns,
        unknown_review_columns=mapping_result.unknown_review_columns,
        not_applicable_count=not_applicable_total,
        issues=all_issues,
        records=records,
    )
