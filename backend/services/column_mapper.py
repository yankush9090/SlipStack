import re
from typing import Dict, List, Literal, Optional, Set, Tuple

from schemas.payroll import ColumnClassification, ColumnMappingEntry, ColumnMappingResult

FieldCategory = Literal["employee", "earning", "deduction", "employer_contribution", "total"]

# Canonical SlipStack payroll fields with explicit, non-overlapping aliases.
# IMPORTANT: 'ESIC NO' is strictly an employee identifier, NEVER an ESI deduction.
CANONICAL_FIELDS: List[dict] = [
    # --- Employee Info ---
    {
        "field": "employee_name",
        "label": "Employee Name",
        "category": "employee",
        "required": True,
        "aliases": ["employee name", "emp name", "staff name", "full name", "name of employee", "name"],
    },
    {
        "field": "employee_id",
        "label": "Employee ID",
        "category": "employee",
        "required": True,
        "aliases": [
            "employee id", "emp id", "emp code", "employee code",
            "employee number", "employee no", "emp no", "staff id", "staff code",
        ],
    },
    {
        "field": "designation",
        "label": "Designation",
        "category": "employee",
        "required": False,
        "aliases": ["designation", "role", "job title", "position"],
    },
    {
        "field": "department",
        "label": "Department",
        "category": "employee",
        "required": False,
        "aliases": ["department", "dept", "division", "team"],
    },
    {
        "field": "location",
        "label": "Location",
        "category": "employee",
        "required": False,
        "aliases": ["location", "work location", "branch", "city", "office"],
    },
    {
        "field": "date_of_joining",
        "label": "Date of Joining",
        "category": "employee",
        "required": False,
        "aliases": ["date of joining", "date of join", "joining date", "doj", "hire date"],
    },
    {
        "field": "month_year",
        "label": "Month / Year",
        "category": "employee",
        "required": False,
        "aliases": ["month year", "payroll month", "salary month", "month", "pay period", "period"],
    },
    {
        "field": "working_days",
        "label": "Working Days",
        "category": "employee",
        "required": False,
        "aliases": ["working days", "total working days", "month days", "calendar days", "total days"],
    },
    {
        "field": "days_present",
        "label": "Days Present / Paid Days",
        "category": "employee",
        "required": False,
        "aliases": [
            "days present", "no of days present", "present days", "paid days",
            "payable days", "worked days", "attendance days",
        ],
    },
    {
        "field": "lop_days",
        "label": "Loss of Pay (LOP)",
        "category": "employee",
        "required": False,
        "aliases": ["loss of pay", "lop", "lop days", "no of lop", "lwp", "absent days"],
    },
    {
        "field": "bank_name",
        "label": "Bank Name",
        "category": "employee",
        "required": False,
        "aliases": ["bank name", "bank"],
    },
    {
        "field": "bank_account_no",
        "label": "Bank Account No",
        "category": "employee",
        "required": False,
        "aliases": [
            "bank account no", "bank account number", "bank account", "bank a c no",
            "bank acc no", "account no", "account number", "a c no", "ac no",
        ],
    },
    {
        "field": "ifsc_code",
        "label": "IFSC Code",
        "category": "employee",
        "required": False,
        "aliases": ["ifsc code", "ifsc", "bank ifsc"],
    },
    {
        "field": "pan",
        "label": "PAN",
        "category": "employee",
        "required": False,
        "aliases": ["pan", "pan no", "pan number"],
    },
    {
        "field": "uan",
        "label": "UAN",
        "category": "employee",
        "required": False,
        "aliases": ["uan", "uan no", "uan number"],
    },
    {
        "field": "pf_no",
        "label": "PF Number",
        "category": "employee",
        "required": False,
        "aliases": ["pf no", "pf number", "epf no", "provident fund no", "provident fund number"],
    },
    {
        "field": "esic_no",
        "label": "ESIC Number",
        "category": "employee",
        "required": False,
        "aliases": ["esic no", "esic number", "esi no", "esi number", "ip number"],
    },
    {
        "field": "email",
        "label": "Email",
        "category": "employee",
        "required": False,
        "aliases": ["email", "email address", "official email", "work email"],
    },
    # --- Earnings ---
    {
        "field": "basic",
        "label": "Basic Salary",
        "category": "earning",
        "required": False,
        "aliases": ["basic salary", "basic", "basic pay"],
    },
    {
        "field": "hra",
        "label": "HRA",
        "category": "earning",
        "required": False,
        "aliases": ["hra", "house rent allowance", "house rent"],
    },
    {
        "field": "da",
        "label": "DA",
        "category": "earning",
        "required": False,
        "aliases": ["da", "dearness allowance", "dearness", "d a"],
    },
    {
        "field": "conveyance",
        "label": "Conveyance",
        "category": "earning",
        "required": False,
        "aliases": ["conveyance", "conveyance allowance", "transport allowance", "travel allowance"],
    },
    {
        "field": "special_allowance",
        "label": "Special Allowance",
        "category": "earning",
        "required": False,
        "aliases": ["special allowance", "spl allowance", "special allow"],
    },
    {
        "field": "medical_allowance",
        "label": "Medical Allowance",
        "category": "earning",
        "required": False,
        "aliases": ["medical allowance", "medical", "med allowance"],
    },
    {
        "field": "lta",
        "label": "LTA",
        "category": "earning",
        "required": False,
        "aliases": ["lta", "leave travel allowance", "leave travel"],
    },
    {
        "field": "incentive",
        "label": "Incentive",
        "category": "earning",
        "required": False,
        "aliases": [
            "incentive", "incentives", "performance incentive",
            "sales incentive", "variable incentive", "monthly incentive",
        ],
    },
    {
        "field": "bonus",
        "label": "Bonus",
        "category": "earning",
        "required": False,
        "aliases": ["bonus", "variable pay", "performance bonus", "ex gratia", "annual bonus", "festival bonus"],
    },
    {
        "field": "overtime",
        "label": "Overtime",
        "category": "earning",
        "required": False,
        "aliases": ["overtime", "ot", "overtime pay", "ot amount", "overtime amount", "ot pay"],
    },
    {
        "field": "other_earnings",
        "label": "Other Earnings",
        "category": "earning",
        "required": False,
        "aliases": ["other earnings", "other allowance", "misc earnings", "arrears", "other pay"],
    },
    # --- Employee Deductions ---
    {
        "field": "provident_fund",
        "label": "Provident Fund (PF)",
        "category": "deduction",
        "required": False,
        "aliases": [
            "provident fund", "pf", "pf deduction", "employee pf", "epf",
            "pf employee", "ee pf", "ee epf", "epf deduction",
            "pf employee contribution", "employee pf contribution",
            "employee provident fund", "employee epf", "epf employee contribution",
            "employee share pf", "pf ee",
        ],
    },
    {
        "field": "esi",
        "label": "ESI",
        "category": "deduction",
        "required": False,
        "aliases": [
            "esi", "esic", "employee state insurance", "esi deduction",
            "employee esi", "esic deduction", "ee esi",
            "esi employee", "esi employee contribution", "employee esi contribution",
            "employee esic", "employee esic deduction", "employee share esi", "esi ee",
        ],
    },
    {
        "field": "professional_tax",
        "label": "Professional Tax",
        "category": "deduction",
        "required": False,
        "aliases": [
            "professional tax", "proffessional tax", "profession tax", "pt",
            "p tax", "ptax", "prof tax",
        ],
    },
    {
        "field": "income_tax",
        "label": "TDS / Income Tax",
        "category": "deduction",
        "required": False,
        "aliases": ["tds", "income tax", "tds income tax", "tax deducted at source", "it deduction"],
    },
    {
        "field": "gratuity",
        "label": "Gratuity",
        "category": "deduction",
        "required": False,
        "aliases": ["gratuity", "gratuity amount", "gratuity deduction", "employee gratuity"],
    },
    {
        "field": "advance",
        "label": "Advance / Loan",
        "category": "deduction",
        "required": False,
        "aliases": ["advance", "advances", "salary advance", "loan", "loan recovery", "advance deduction"],
    },
    {
        "field": "insurance",
        "label": "Insurance",
        "category": "deduction",
        "required": False,
        "aliases": [
            "insurance", "insurance deduction", "mediclaim", "health insurance",
            "group insurance", "employee insurance", "employee insurance deduction",
        ],
    },
    {
        "field": "other_deductions",
        "label": "Other Deductions",
        "category": "deduction",
        "required": False,
        "aliases": ["other deductions", "other deduction", "misc deduction", "misc deductions", "lwf", "employee lwf", "other recovery"],
    },
    # --- Employer Contributions (strictly EXCLUDED from employee-facing payslips & totals) ---
    {
        "field": "employer_pf",
        "label": "Employer PF",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer pf", "er pf", "pf employer", "employer epf", "epf employer",
            "employer provident fund", "provident fund employer",
            "pf employer contribution", "employer pf contribution",
            "epf employer contribution", "employer epf contribution",
            "employer share pf", "company pf", "pf er",
        ],
    },
    {
        "field": "employer_esi",
        "label": "Employer ESI",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer esi", "er esi", "esi employer", "employer esic", "esic employer",
            "esi employer contribution", "employer esi contribution",
            "esic employer contribution", "employer esic contribution",
            "employer share esi", "company esi", "esi er",
        ],
    },
    {
        "field": "employer_gratuity",
        "label": "Employer Gratuity",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer gratuity", "er gratuity", "gratuity employer",
            "employer gratuity contribution", "gratuity employer contribution",
            "company gratuity", "gratuity er",
        ],
    },
    {
        "field": "employer_insurance",
        "label": "Employer Insurance",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer insurance", "er insurance", "insurance employer",
            "employer insurance contribution", "insurance employer contribution",
            "employer mediclaim", "employer health insurance", "company insurance",
            "employer group insurance",
        ],
    },
    {
        "field": "employer_lwf",
        "label": "Employer LWF",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer lwf", "er lwf", "lwf employer",
            "employer lwf contribution", "lwf employer contribution",
            "employer labour welfare fund", "company lwf", "lwf er",
        ],
    },
    {
        "field": "employer_contribution",
        "label": "Employer Contribution",
        "category": "employer_contribution",
        "required": False,
        "aliases": [
            "employer contribution", "employer contributions", "er contribution",
            "total employer contribution", "company contribution", "company contributions",
            "employer share", "total er contribution", "ctc contribution",
        ],
    },
    # --- Totals ---
    {
        "field": "gross_earnings",
        "label": "Gross Earnings",
        "category": "total",
        "required": False,
        "aliases": [
            "gross earnings", "gross salary", "gross total", "gross pay",
            "total earnings", "gross", "total gross",
        ],
    },
    {
        "field": "total_deductions",
        "label": "Total Deductions",
        "category": "total",
        "required": False,
        "aliases": ["total deductions", "total deduction", "deductions total", "total ded"],
    },
    {
        "field": "net_salary",
        "label": "Net Salary",
        "category": "total",
        "required": False,
        "aliases": [
            "net salary", "net pay", "take home", "take home pay",
            "amount payable", "payable amount", "net amount", "net payable", "net",
        ],
    },
]

FIELD_DEFS_BY_NAME: Dict[str, dict] = {f["field"]: f for f in CANONICAL_FIELDS}
EARNING_FIELDS: Set[str] = {f["field"] for f in CANONICAL_FIELDS if f["category"] == "earning"}
DEDUCTION_FIELDS: Set[str] = {f["field"] for f in CANONICAL_FIELDS if f["category"] == "deduction"}
EMPLOYER_CONTRIBUTION_FIELDS: Set[str] = {
    f["field"] for f in CANONICAL_FIELDS if f["category"] == "employer_contribution"
}
TOTAL_FIELDS: Set[str] = {f["field"] for f in CANONICAL_FIELDS if f["category"] == "total"}


def normalize_header(header: str) -> str:
    """Normalize spreadsheet header for deterministic alias matching."""
    text = str(header or "").strip().lower()
    # Strip trailing disambiguation suffix like " (2)"
    text = re.sub(r"\(\d+\)$", "", text).strip()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _build_alias_index() -> Dict[str, List[Tuple[str, float, str]]]:
    """Map normalized alias -> list of (field_name, confidence, match_type)."""
    index: Dict[str, List[Tuple[str, float, str]]] = {}
    for fdef in CANONICAL_FIELDS:
        field_name = fdef["field"]
        label_norm = normalize_header(fdef["label"])
        field_norm = normalize_header(field_name)
        for key in {label_norm, field_norm}:
            if key:
                index.setdefault(key, []).append((field_name, 1.0, "exact"))
        for alias in fdef["aliases"]:
            anorm = normalize_header(alias)
            if not anorm:
                continue
            existing = index.get(anorm, [])
            if any(e[0] == field_name for e in existing):
                continue
            conf = 1.0 if anorm in {label_norm, field_norm} else 0.92
            mtype = "exact" if conf == 1.0 else "alias"
            index.setdefault(anorm, []).append((field_name, conf, mtype))
    return index


_ALIAS_INDEX = _build_alias_index()


_EMPLOYER_CONTEXT_TOKENS = {"employer", "emplyr", "empr", "company", "ctc", "org"}
_CONTRIB_HINT_TOKENS = {"contrib", "contribution", "contributions", "share", "eps", "edli", "admin", "charges"}
_CATEGORY_TO_BUCKET = {
    "employee": "employee_information",
    "earning": "employee_earnings",
    "deduction": "employee_deductions",
    "employer_contribution": "employer_contributions",
    "total": "payroll_summary",
}


def is_employer_side_header(header: str) -> bool:
    """Detect whether a header contextually refers to an employer-side contribution."""
    norm = normalize_header(header)
    if not norm:
        return False
    tokens = set(norm.split())
    if tokens & _EMPLOYER_CONTEXT_TOKENS:
        # Avoid flagging "company name" / "company address" as employer contributions
        if tokens & {"pf", "epf", "esi", "esic", "gratuity", "insurance", "mediclaim", "lwf", "contrib", "contribution", "contributions", "share", "eps", "edli"}:
            return True
    if "er" in tokens and (tokens & {"pf", "epf", "esi", "esic", "gratuity", "insurance", "lwf", "contribution", "contributions", "share"}):
        return True
    return False


def _substring_candidates(header_norm: str) -> List[Tuple[str, float]]:
    """Suggest lower-confidence candidates for headers that do not match an alias verbatim."""
    if not header_norm or len(header_norm) < 3:
        return []
    hits: List[Tuple[str, float]] = []
    header_tokens = set(header_norm.split())
    employer_ctx = is_employer_side_header(header_norm)
    for fdef in CANONICAL_FIELDS:
        # Strict contextual guard: NEVER suggest employee earning/deduction for employer-side columns
        if employer_ctx and fdef["category"] in {"earning", "deduction"}:
            continue
        best_score = 0.0
        for alias in fdef["aliases"]:
            anorm = normalize_header(alias)
            if not anorm:
                continue
            alias_tokens = set(anorm.split())
            if not alias_tokens:
                continue
            overlap = header_tokens & alias_tokens
            if overlap and len(overlap) == len(alias_tokens) and len(anorm) >= 4:
                # Guard against mapping "employer pf" into "pf" or "esic no" into "esi"
                if fdef["field"] in {"provident_fund", "esi", "gratuity", "insurance"} and (
                    "employer" in header_tokens or "er" in header_tokens or "no" in header_tokens or "number" in header_tokens
                ):
                    continue
                if fdef["field"] == "employee_name" and ("bank" in header_tokens or "company" in header_tokens or "father" in header_tokens):
                    continue
                ratio = len(overlap) / max(len(header_tokens), len(alias_tokens))
                score = round(0.55 + 0.25 * ratio, 2)
                if score > best_score:
                    best_score = score
        if best_score >= 0.55:
            hits.append((fdef["field"], best_score))
    hits.sort(key=lambda item: item[1], reverse=True)
    return hits


def map_columns(
    headers: List[str],
    saved_template_mapping: Optional[Dict[str, Optional[str]]] = None,
    manual_mapping: Optional[Dict[str, Optional[str]]] = None,
    require_employee_id: bool = True,
) -> ColumnMappingResult:
    """
    Map spreadsheet headers to canonical SlipStack payroll fields.
    - Applies manual_mapping overrides first, then saved_template_mapping, then intelligent auto-mapping.
    - NEVER silently maps an ambiguous column (multiple columns matching one field,
      or one column matching multiple fields with similar confidence).
    """
    header_set = set(headers)
    used_headers: Set[str] = set()
    assigned: Dict[str, Tuple[Optional[str], float, str, List[str]]] = {}
    template_missing: List[str] = []

    # Step 1: Apply explicit manual overrides
    if manual_mapping:
        for field_name, col in manual_mapping.items():
            if field_name not in FIELD_DEFS_BY_NAME:
                continue
            if col and col in header_set:
                assigned[field_name] = (col, 1.0, "manual", [col])
                used_headers.add(col)
            elif col is None:
                # Explicitly cleared by user
                assigned[field_name] = (None, 0.0, "unmapped", [])

    # Step 2: Apply saved template mappings for fields not manually overridden
    if saved_template_mapping:
        for field_name, col in saved_template_mapping.items():
            if field_name in assigned or field_name not in FIELD_DEFS_BY_NAME:
                continue
            if col and col in header_set and col not in used_headers:
                assigned[field_name] = (col, 1.0, "template", [col])
                used_headers.add(col)
            elif col and col not in header_set:
                template_missing.append(f"{field_name}:{col}")

    # Step 3: Auto-detect remaining columns deterministically
    field_to_matches: Dict[str, List[Tuple[str, float, str]]] = {}
    header_to_fields: Dict[str, List[Tuple[str, float, str]]] = {}

    for header in headers:
        if header in used_headers:
            continue
        norm = normalize_header(header)
        if not norm:
            continue

        direct = _ALIAS_INDEX.get(norm)
        if direct:
            matches = [(f, c, t) for (f, c, t) in direct if f not in assigned]
        else:
            sub = _substring_candidates(norm)
            matches = [(f, c, "alias") for (f, c) in sub if f not in assigned]

        if not matches:
            continue

        # Sort highest confidence first
        matches.sort(key=lambda m: m[1], reverse=True)
        top_conf = matches[0][1]
        top_matches = [m for m in matches if abs(m[1] - top_conf) < 0.05]

        header_to_fields[header] = top_matches
        for f_name, conf, mtype in top_matches:
            field_to_matches.setdefault(f_name, []).append((header, conf, mtype))

    # Resolve unambiguous 1-to-1 matches vs ambiguous collisions
    for fdef in CANONICAL_FIELDS:
        field_name = fdef["field"]
        if field_name in assigned:
            continue
        matches = field_to_matches.get(field_name, [])
        if not matches:
            assigned[field_name] = (None, 0.0, "unmapped", [])
            continue

        # Filter to headers still unused
        matches = [m for m in matches if m[0] not in used_headers]
        if not matches:
            assigned[field_name] = (None, 0.0, "unmapped", [])
            continue

        matches.sort(key=lambda m: m[1], reverse=True)
        top_conf = matches[0][1]
        tied_cols = [m[0] for m in matches if abs(m[1] - top_conf) < 0.05]

        if len(tied_cols) > 1:
            # Multiple columns compete for the same field -> AMBIGUOUS (do not auto-pick!)
            assigned[field_name] = (None, 0.5, "ambiguous", tied_cols)
            continue

        chosen_header, chosen_conf, chosen_type = matches[0]
        # Check if that same header also ties for another unassigned field
        competing_fields = [
            f for (f, _, _) in header_to_fields.get(chosen_header, []) if f not in assigned
        ]
        if len(competing_fields) > 1:
            assigned[field_name] = (None, 0.5, "ambiguous", [chosen_header])
            continue

        # Substring-only match (< 0.85) is treated as ambiguous suggestion so user verifies it
        if chosen_conf < 0.85:
            assigned[field_name] = (None, chosen_conf, "ambiguous", [chosen_header])
            continue

        assigned[field_name] = (chosen_header, chosen_conf, chosen_type, [chosen_header])
        used_headers.add(chosen_header)

    entries: List[ColumnMappingEntry] = []
    mapping_dict: Dict[str, Optional[str]] = {}
    ambiguous_fields: List[str] = []
    missing_required: List[str] = []

    for fdef in CANONICAL_FIELDS:
        field_name = fdef["field"]
        is_req = fdef["required"] if field_name != "employee_id" else require_employee_id
        col, conf, mstatus, cands = assigned.get(field_name, (None, 0.0, "unmapped", []))

        entries.append(
            ColumnMappingEntry(
                field=field_name,
                label=fdef["label"],
                category=fdef["category"],
                required=is_req,
                source_column=col,
                confidence=conf,
                status=mstatus,  # type: ignore[arg-type]
                candidates=cands,
            )
        )
        mapping_dict[field_name] = col
        if mstatus == "ambiguous":
            ambiguous_fields.append(field_name)
        if is_req and not col:
            missing_required.append(field_name)

    unmapped_columns = [h for h in headers if h not in used_headers]

    # Build explicit 6-bucket classification for EVERY column in the spreadsheet
    mapped_header_to_entry = {
        e.source_column: e for e in entries if e.source_column
    }
    column_classifications: List[ColumnClassification] = []
    excluded_employer_columns: List[str] = []
    unknown_review_columns: List[str] = []

    for header in headers:
        entry = mapped_header_to_entry.get(header)
        if entry:
            bucket = _CATEGORY_TO_BUCKET[entry.category]
            if bucket == "employer_contributions":
                excluded_employer_columns.append(header)
            column_classifications.append(
                ColumnClassification(
                    header=header,
                    classification=bucket,  # type: ignore[arg-type]
                    mapped_field=entry.field,
                    confidence=entry.confidence,
                    possible_employer_contribution=(bucket == "employer_contributions"),
                    reason=(
                        "Employer-side contribution — excluded from employee payslip"
                        if bucket == "employer_contributions"
                        else f"Mapped to {entry.label} ({entry.status})"
                    ),
                )
            )
        elif is_employer_side_header(header):
            # Contextually recognized employer contribution column -> strictly exclude!
            excluded_employer_columns.append(header)
            column_classifications.append(
                ColumnClassification(
                    header=header,
                    classification="employer_contributions",
                    mapped_field=None,
                    confidence=0.85,
                    possible_employer_contribution=True,
                    reason="Detected employer-side contribution keywords — excluded from employee payslip",
                )
            )
        else:
            norm_tokens = set(normalize_header(header).split())
            maybe_employer = bool(norm_tokens & _CONTRIB_HINT_TOKENS) or bool(norm_tokens & {"er", "ctc", "gratuity", "edli", "eps"})
            unknown_review_columns.append(header)
            column_classifications.append(
                ColumnClassification(
                    header=header,
                    classification="unknown_needs_review",
                    mapped_field=None,
                    confidence=0.0,
                    possible_employer_contribution=maybe_employer,
                    reason=(
                        "Unrecognized column (possible employer contribution) — excluded pending admin review"
                        if maybe_employer
                        else "Unrecognized column — excluded from employee payslip until classified"
                    ),
                )
            )

    return ColumnMappingResult(
        entries=entries,
        mapping=mapping_dict,
        ambiguous_fields=ambiguous_fields,
        missing_required_fields=missing_required,
        unmapped_columns=unmapped_columns,
        template_missing_columns=template_missing,
        column_classifications=column_classifications,
        excluded_employer_columns=excluded_employer_columns,
        unknown_review_columns=unknown_review_columns,
    )
