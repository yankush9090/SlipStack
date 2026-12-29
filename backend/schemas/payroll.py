from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class ValidationSeverity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class BatchStatus(str, Enum):
    UPLOADED = "uploaded"
    VALIDATING = "validating"
    VALIDATION_FAILED = "validation_failed"
    READY_FOR_APPROVAL = "ready_for_approval"
    APPROVED = "approved"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FormulaCellInfo(BaseModel):
    formula: str
    has_cached_value: bool
    cached_value: Any = None
    error_token: Optional[str] = None
    column_letter: str = ""
    excel_row_number: int = 0
    header: str = ""


class ParsedRow(BaseModel):
    excel_row_number: int
    raw_cells: Dict[str, Any] = Field(default_factory=dict)
    formula_cells: Dict[str, FormulaCellInfo] = Field(default_factory=dict)


class ParsedSheet(BaseModel):
    sheet_name: str
    header_row_number: int  # 1-based Excel row number
    headers: List[str]
    column_letters: Dict[str, str] = Field(default_factory=dict)  # header -> Excel column letter
    rows: List[ParsedRow] = Field(default_factory=list)
    total_raw_rows: int = 0
    skipped_empty_rows: int = 0
    sample_rows: List[Dict[str, Any]] = Field(default_factory=list)
    formula_summary: Dict[str, int] = Field(default_factory=dict)


class ColumnMappingEntry(BaseModel):
    field: str
    label: str
    category: Literal["employee", "earning", "deduction", "employer_contribution", "total"]
    required: bool = False
    source_column: Optional[str] = None
    confidence: float = 0.0
    status: Literal["exact", "alias", "template", "manual", "ambiguous", "unmapped"] = "unmapped"
    candidates: List[str] = Field(default_factory=list)


class ColumnClassification(BaseModel):
    header: str
    classification: Literal[
        "employee_earnings",
        "employee_deductions",
        "employer_contributions",
        "employee_information",
        "payroll_summary",
        "unknown_needs_review",
    ]
    mapped_field: Optional[str] = None
    confidence: float = 0.0
    possible_employer_contribution: bool = False
    reason: str = ""


class ColumnMappingResult(BaseModel):
    entries: List[ColumnMappingEntry]
    mapping: Dict[str, Optional[str]]
    ambiguous_fields: List[str] = Field(default_factory=list)
    missing_required_fields: List[str] = Field(default_factory=list)
    unmapped_columns: List[str] = Field(default_factory=list)
    template_missing_columns: List[str] = Field(default_factory=list)
    column_classifications: List[ColumnClassification] = Field(default_factory=list)
    excluded_employer_columns: List[str] = Field(default_factory=list)
    unknown_review_columns: List[str] = Field(default_factory=list)


class CalculationPolicy(BaseModel):
    require_employee_id: bool = True
    allow_negative_amounts: bool = False
    total_source_policy: Literal["calculated", "excel", "flag_mismatch"] = "flag_mismatch"
    rounding_mode: Literal["ROUND_HALF_UP", "ROUND_HALF_EVEN", "ROUND_DOWN", "ROUND_UP"] = "ROUND_HALF_UP"
    decimal_places: int = Field(default=2, ge=0, le=2)
    mismatch_tolerance: str = "1.00"
    show_bank_details_on_slip: bool = True
    gratuity_treatment: Literal["employee_deduction", "employer_contribution", "ignore"] = "employee_deduction"
    custom_earning_fields: List[str] = Field(default_factory=list)
    custom_deduction_fields: List[str] = Field(default_factory=list)
    employer_contribution_fields: List[str] = Field(default_factory=list)
    allow_na_deductions: bool = True
    mandatory_deduction_fields: List[str] = Field(default_factory=list)

    def tolerance_decimal(self) -> Decimal:
        try:
            return Decimal(str(self.mismatch_tolerance))
        except Exception:
            return Decimal("1.00")


class ValidationIssue(BaseModel):
    code: str
    severity: ValidationSeverity
    message: str
    row_number: Optional[int] = None
    column: Optional[str] = None
    column_letter: Optional[str] = None
    field: Optional[str] = None
    value: Optional[str] = None
    employee_code: Optional[str] = None


class CalculationBreakdown(BaseModel):
    earnings: Dict[str, str] = Field(default_factory=dict)
    deductions: Dict[str, str] = Field(default_factory=dict)
    employer_contributions: Dict[str, str] = Field(default_factory=dict)
    calculated_gross: str = "0.00"
    calculated_deductions: str = "0.00"
    calculated_net: str = "0.00"
    calculated_employer_contributions: str = "0.00"
    excel_gross: Optional[str] = None
    excel_deductions: Optional[str] = None
    excel_net: Optional[str] = None
    gross_diff: Optional[str] = None
    deductions_diff: Optional[str] = None
    net_diff: Optional[str] = None
    effective_gross: str = "0.00"
    effective_deductions: str = "0.00"
    effective_net: str = "0.00"
    total_source_used: str = "calculated"
    rounding_mode: str = "ROUND_HALF_UP"
    not_applicable_components: List[str] = Field(default_factory=list)
    zero_components: List[str] = Field(default_factory=list)
    missing_deduction_components: List[str] = Field(default_factory=list)


class ValidatedEmployeeRecord(BaseModel):
    excel_row_number: int
    employee_code: Optional[str] = None
    employee_name: Optional[str] = None
    normalized_data: Dict[str, Any] = Field(default_factory=dict)
    raw_data: Dict[str, Any] = Field(default_factory=dict)
    calculation: CalculationBreakdown
    status: Literal["valid", "warning", "error"] = "valid"
    issues: List[ValidationIssue] = Field(default_factory=list)


class ValidationReport(BaseModel):
    total_employees: int = 0
    valid_employees: int = 0
    warning_employees: int = 0
    invalid_employees: int = 0
    duplicate_records: int = 0
    missing_fields: int = 0
    financial_mismatches: int = 0
    formula_errors: int = 0
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    total_gross: str = "0.00"
    total_deductions: str = "0.00"
    total_net: str = "0.00"
    total_employer_contributions: str = "0.00"
    can_approve: bool = False
    requires_warning_ack: bool = False
    auto_mapping_confident: bool = True
    detected_earning_columns: List[str] = Field(default_factory=list)
    detected_deduction_columns: List[str] = Field(default_factory=list)
    excluded_employer_columns: List[str] = Field(default_factory=list)
    unknown_review_columns: List[str] = Field(default_factory=list)
    not_applicable_count: int = 0
    issues: List[ValidationIssue] = Field(default_factory=list)
    records: List[ValidatedEmployeeRecord] = Field(default_factory=list)


class ReconciliationReport(BaseModel):
    passed: bool
    excel_employee_count: int
    processed_employee_count: int
    generated_pdf_count: int
    excel_gross_total: str
    generated_gross_total: str
    gross_diff: str
    excel_deduction_total: str
    generated_deduction_total: str
    deduction_diff: str
    excel_net_total: str
    generated_net_total: str
    net_diff: str
    tolerance: str = "0.00"
    discrepancies: List[str] = Field(default_factory=list)
    failed_employees: List[Dict[str, Any]] = Field(default_factory=list)


class ApproveBatchRequest(BaseModel):
    accepted_warnings: List[str] = Field(default_factory=list)
    confirmation: bool = False


class SaveMappingTemplateRequest(BaseModel):
    company_id: str
    template_name: str = Field(..., min_length=1, max_length=100)
    sheet_name: Optional[str] = None
    header_row_hint: Optional[int] = None
    mapping_json: Dict[str, Optional[str]]
    is_default: bool = False
