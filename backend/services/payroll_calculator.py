import re
from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
)
from typing import Dict, Optional, Set, Tuple

from schemas.payroll import CalculationBreakdown, CalculationPolicy, ParsedRow
from services.column_mapper import (
    DEDUCTION_FIELDS,
    EARNING_FIELDS,
    EMPLOYER_CONTRIBUTION_FIELDS,
    is_employer_side_header,
)

ROUNDING_MODES = {
    "ROUND_HALF_UP": ROUND_HALF_UP,
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
    "ROUND_DOWN": ROUND_DOWN,
    "ROUND_UP": ROUND_UP,
}

_CURRENCY_CLEAN_RE = re.compile(r"[₹,\s]|(?i:\brs\.?\b)|(?i:\binr\b)")
NA_TOKENS = {
    "",
    "nan",
    "none",
    "null",
    "na",
    "n/a",
    "not applicable",
    "not provided",
    "not available",
    "nil",
    "-",
    "--",
}


def get_quantizer(decimal_places: int = 2) -> Decimal:
    if decimal_places <= 0:
        return Decimal("1")
    return Decimal("0." + "0" * decimal_places)


def quantize_money(value: Decimal, policy: CalculationPolicy) -> Decimal:
    mode = ROUNDING_MODES.get(policy.rounding_mode, ROUND_HALF_UP)
    return value.quantize(get_quantizer(policy.decimal_places), rounding=mode)


def format_decimal(value: Optional[Decimal], decimal_places: int = 2) -> str:
    if value is None:
        return "0.00" if decimal_places == 2 else "0"
    q = get_quantizer(decimal_places)
    return f"{value.quantize(q, rounding=ROUND_HALF_UP):f}"


def parse_decimal_strict(value: object) -> Tuple[Optional[Decimal], Optional[str]]:
    """
    Strictly parse a spreadsheet monetary cell into Decimal.
    Returns (Decimal | None, error_message | None).
    - Blank / None -> (None, None)
    - Invalid text (e.g. 'abc') -> (None, "Invalid numeric value: 'abc'")
    - Parenthesized negative '(500.00)' -> (Decimal('-500.00'), None)
    - Never silently converts bad strings to 0.
    """
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, f"Boolean value '{value}' is not a valid amount"
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            return None, f"Non-finite numeric value: {value}"
        return value, None
    if isinstance(value, int):
        return Decimal(value), None
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None, f"Non-finite numeric value: {value}"
        return Decimal(str(value)), None

    s = str(value).strip()
    if s.lower() in NA_TOKENS:
        return None, None

    negative_paren = False
    if s.startswith("(") and s.endswith(")"):
        negative_paren = True
        s = s[1:-1].strip()

    cleaned = _CURRENCY_CLEAN_RE.sub("", s)
    if cleaned in {"", "-", "."}:
        return None, f"Invalid numeric value: '{value}'"

    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None, f"Invalid numeric value: '{value}'"

    if dec.is_nan() or dec.is_infinite():
        return None, f"Non-finite numeric value: '{value}'"

    if negative_paren:
        dec = -abs(dec)
    return dec, None


def format_indian_currency(value: Decimal | str | int | None, decimal_places: int = 2) -> str:
    """Format a Decimal monetary amount in Indian numbering system (e.g., 1,23,456.78)."""
    if value is None:
        dec = Decimal("0")
    elif isinstance(value, Decimal):
        dec = value
    else:
        parsed, err = parse_decimal_strict(value)
        dec = parsed if (parsed is not None and err is None) else Decimal("0")

    neg = dec < 0
    dec = abs(dec)
    q = get_quantizer(decimal_places)
    formatted = f"{dec.quantize(q, rounding=ROUND_HALF_UP):f}"

    if "." in formatted:
        whole, frac = formatted.split(".", 1)
    else:
        whole, frac = formatted, ""

    if len(whole) > 3:
        last_three = whole[-3:]
        rest = whole[:-3]
        chunks = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        whole_fmt = ",".join(chunks) + "," + last_three
    else:
        whole_fmt = whole

    result = f"{whole_fmt}.{frac}" if frac else whole_fmt
    return f"-{result}" if neg else result


def calculate_row_payroll(
    row: ParsedRow,
    mapping: Dict[str, Optional[str]],
    policy: CalculationPolicy,
) -> Tuple[CalculationBreakdown, Dict[str, Tuple[str, Optional[str]]]]:
    """
    Compute earnings, employee deductions, employer contributions, and net salary using Decimal arithmetic.
    Returns (CalculationBreakdown, parse_errors_by_field_or_header).
    `parse_errors_by_field_or_header` maps field -> (header_name, error_message).
    """
    parse_errors: Dict[str, Tuple[str, Optional[str]]] = {}

    earnings: Dict[str, Decimal] = {}
    deductions: Dict[str, Decimal] = {}
    employer_contribs: Dict[str, Decimal] = {}
    not_applicable_components: list[str] = []
    zero_components: list[str] = []
    missing_deduction_components: list[str] = []

    def _read_amount(key: str, header: str) -> Optional[Decimal]:
        # Formula cells without cached value or with Excel error token MUST NOT be treated as 0
        finfo = row.formula_cells.get(header)
        if finfo:
            if finfo.error_token:
                parse_errors[key] = (header, f"Formula error {finfo.error_token} ({finfo.formula})")
                return None
            if not finfo.has_cached_value:
                parse_errors[key] = (
                    header,
                    f"Formula '{finfo.formula}' has no cached value. Open and save the workbook in Excel before uploading.",
                )
                return None

        raw_val = row.raw_cells.get(header)
        dec, err = parse_decimal_strict(raw_val)
        if err:
            parse_errors[key] = (header, err)
            return None
        if dec is None:
            return None
        q_val = quantize_money(dec, policy)
        if q_val == Decimal("0"):
            zero_components.append(key)
        return q_val

    used_headers: Set[str] = set()

    # 1. Canonical earning fields (NA / blank optional earnings are excluded cleanly)
    for field_name in sorted(EARNING_FIELDS):
        header = mapping.get(field_name)
        if not header:
            continue
        # Strict safety guard: never allow an employer-side header into employee earnings
        if is_employer_side_header(header):
            continue
        used_headers.add(header)
        amt = _read_amount(field_name, header)
        if amt is not None:
            earnings[field_name] = amt
        elif field_name not in parse_errors:
            not_applicable_components.append(field_name)

    # Custom company-configured earning columns (matched by exact header name)
    for col_name in policy.custom_earning_fields:
        if col_name in row.raw_cells and col_name not in used_headers:
            if is_employer_side_header(col_name):
                continue
            used_headers.add(col_name)
            key = f"custom_earning:{col_name}"
            amt = _read_amount(key, col_name)
            if amt is not None:
                earnings[col_name] = amt
            elif key not in parse_errors:
                not_applicable_components.append(col_name)

    # 2. Canonical employee deduction fields
    mandatory_deds = {f.strip().lower() for f in (policy.mandatory_deduction_fields or [])}
    for field_name in sorted(DEDUCTION_FIELDS):
        header = mapping.get(field_name)
        if not header:
            if field_name.lower() in mandatory_deds:
                missing_deduction_components.append(field_name)
            continue
        # Strict safety guard: never allow an employer-side header into employee deductions
        if is_employer_side_header(header):
            continue
        used_headers.add(header)
        amt = _read_amount(field_name, header)
        if amt is None:
            if field_name not in parse_errors:
                if field_name.lower() in mandatory_deds or not policy.allow_na_deductions:
                    missing_deduction_components.append(field_name)
                else:
                    not_applicable_components.append(field_name)
            continue
        if field_name == "gratuity":
            if policy.gratuity_treatment == "employee_deduction":
                deductions[field_name] = amt
            elif policy.gratuity_treatment == "employer_contribution":
                employer_contribs["employer_gratuity"] = (
                    employer_contribs.get("employer_gratuity", Decimal("0")) + amt
                )
            # 'ignore' leaves gratuity out of both totals while preserving raw_data
        else:
            deductions[field_name] = amt

    # Custom company-configured deduction columns
    for col_name in policy.custom_deduction_fields:
        if col_name in row.raw_cells and col_name not in used_headers:
            if is_employer_side_header(col_name):
                continue
            used_headers.add(col_name)
            key = f"custom_deduction:{col_name}"
            amt = _read_amount(key, col_name)
            if amt is not None:
                deductions[col_name] = amt
            elif key not in parse_errors:
                if col_name.lower() in mandatory_deds or not policy.allow_na_deductions:
                    missing_deduction_components.append(col_name)
                else:
                    not_applicable_components.append(col_name)

    # 3. Employer contributions (strictly separate from employee deductions)
    for field_name in sorted(EMPLOYER_CONTRIBUTION_FIELDS):
        header = mapping.get(field_name)
        if not header:
            continue
        used_headers.add(header)
        amt = _read_amount(field_name, header)
        if amt is not None:
            employer_contribs[field_name] = employer_contribs.get(field_name, Decimal("0")) + amt

    for col_name in policy.employer_contribution_fields:
        if col_name in row.raw_cells and col_name not in used_headers:
            used_headers.add(col_name)
            amt = _read_amount(f"employer_contribution:{col_name}", col_name)
            if amt is not None:
                employer_contribs[col_name] = employer_contribs.get(col_name, Decimal("0")) + amt

    # 4. System-calculated totals using Decimal
    calc_gross = quantize_money(sum(earnings.values(), Decimal("0")), policy)
    calc_ded = quantize_money(sum(deductions.values(), Decimal("0")), policy)
    calc_net = quantize_money(calc_gross - calc_ded, policy)
    calc_emp_contrib = quantize_money(sum(employer_contribs.values(), Decimal("0")), policy)

    # 5. Excel-supplied totals (preserved verbatim for auditing)
    excel_gross = _read_amount("gross_earnings", mapping["gross_earnings"]) if mapping.get("gross_earnings") else None
    excel_ded = _read_amount("total_deductions", mapping["total_deductions"]) if mapping.get("total_deductions") else None
    excel_net = _read_amount("net_salary", mapping["net_salary"]) if mapping.get("net_salary") else None

    gross_diff = quantize_money(excel_gross - calc_gross, policy) if excel_gross is not None else None
    ded_diff = quantize_money(excel_ded - calc_ded, policy) if excel_ded is not None else None
    net_diff = quantize_money(excel_net - calc_net, policy) if excel_net is not None else None

    # 6. Effective totals based on company policy (never silently overwrites Excel values!)
    if policy.total_source_policy == "excel":
        eff_gross = excel_gross if excel_gross is not None else calc_gross
        eff_ded = excel_ded if excel_ded is not None else calc_ded
        eff_net = excel_net if excel_net is not None else calc_net
        source_used = "excel" if any(x is not None for x in (excel_gross, excel_ded, excel_net)) else "calculated"
    elif policy.total_source_policy == "flag_mismatch":
        # Preserve Excel-supplied totals when present; diffs are flagged by validation_engine
        eff_gross = excel_gross if excel_gross is not None else calc_gross
        eff_ded = excel_ded if excel_ded is not None else calc_ded
        eff_net = excel_net if excel_net is not None else calc_net
        source_used = "excel" if excel_net is not None else "calculated"
    else:
        eff_gross = calc_gross
        eff_ded = calc_ded
        eff_net = calc_net
        source_used = "calculated"

    dp = policy.decimal_places
    breakdown = CalculationBreakdown(
        earnings={k: format_decimal(v, dp) for k, v in earnings.items()},
        deductions={k: format_decimal(v, dp) for k, v in deductions.items()},
        employer_contributions={k: format_decimal(v, dp) for k, v in employer_contribs.items()},
        calculated_gross=format_decimal(calc_gross, dp),
        calculated_deductions=format_decimal(calc_ded, dp),
        calculated_net=format_decimal(calc_net, dp),
        calculated_employer_contributions=format_decimal(calc_emp_contrib, dp),
        excel_gross=format_decimal(excel_gross, dp) if excel_gross is not None else None,
        excel_deductions=format_decimal(excel_ded, dp) if excel_ded is not None else None,
        excel_net=format_decimal(excel_net, dp) if excel_net is not None else None,
        gross_diff=format_decimal(gross_diff, dp) if gross_diff is not None else None,
        deductions_diff=format_decimal(ded_diff, dp) if ded_diff is not None else None,
        net_diff=format_decimal(net_diff, dp) if net_diff is not None else None,
        effective_gross=format_decimal(eff_gross, dp),
        effective_deductions=format_decimal(eff_ded, dp),
        effective_net=format_decimal(eff_net, dp),
        total_source_used=source_used,
        rounding_mode=policy.rounding_mode,
        not_applicable_components=not_applicable_components,
        zero_components=zero_components,
        missing_deduction_components=missing_deduction_components,
    )
    return breakdown, parse_errors
