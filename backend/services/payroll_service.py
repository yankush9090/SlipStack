import datetime
import io
import zipfile
from typing import Dict, Optional

from core.config import Settings
from core.security import fetch_logo_bytes, sanitize_filename
from schemas.payroll import CalculationPolicy
from services.column_mapper import map_columns
from services.excel_parser import parse_spreadsheet
from services.pdf_service import generate_payslip_pdf, validate_pdf_bytes
from services.reconciliation_service import reconcile_batch
from services.validation_engine import validate_payroll_sheet


def process_payroll_excel(
    file_content: bytes,
    filename: str,
    company_info: Optional[Dict[str, Optional[str]]] = None,
    period_month: Optional[str] = None,
    period_year: Optional[int] = None,
    policy: Optional[CalculationPolicy] = None,
    settings: Optional[Settings] = None,
) -> tuple[bytes, dict]:
    """
    Direct synchronous processing helper backed by the upgraded SlipStack engines
    (parse -> map -> calculate -> validate -> generate validated PDFs -> reconcile -> ZIP).
    Raises ValueError on blocking validation errors or reconciliation mismatch.
    """
    now = datetime.datetime.now()
    eff_month = period_month or now.strftime("%B")
    eff_year = period_year or now.year
    cfg = policy or CalculationPolicy()

    sheet = parse_spreadsheet(file_content, filename)
    mapping_res = map_columns(sheet.headers, require_employee_id=cfg.require_employee_id)
    report = validate_payroll_sheet(sheet, mapping_res, cfg)

    if not report.can_approve:
        first_err = next((i.message for i in report.issues if i.severity.value == "ERROR"), "Validation failed")
        raise ValueError(f"Payroll validation failed ({report.error_count} error(s)). First error: {first_err}")

    logo_bytes = fetch_logo_bytes((company_info or {}).get("logo_url"), settings) if company_info else None

    zip_buffer = io.BytesIO()
    generated_items = []
    failed_employees = []

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for rec in report.records:
            try:
                pdf_bytes = generate_payslip_pdf(
                    record=rec,
                    company_info=company_info or {},
                    period_month=eff_month,
                    period_year=eff_year,
                    logo_bytes=logo_bytes,
                    policy=cfg,
                    generated_at=now,
                )
                is_valid, _, err = validate_pdf_bytes(pdf_bytes)
                if not is_valid:
                    raise RuntimeError(err or "PDF validation failed")
                safe_id = sanitize_filename(rec.employee_code or f"row_{rec.excel_row_number}")
                zf.writestr(f"Payslip_{safe_id}_{eff_month}_{eff_year}.pdf", pdf_bytes)
                generated_items.append({
                    "employee_code": rec.employee_code,
                    "pdf_validated": True,
                    "gross_amount": rec.calculation.effective_gross,
                    "total_deductions": rec.calculation.effective_deductions,
                    "net_amount": rec.calculation.effective_net,
                })
            except Exception as exc:
                failed_employees.append({
                    "excel_row_number": rec.excel_row_number,
                    "employee_code": rec.employee_code,
                    "error": str(exc),
                })

    recon = reconcile_batch(
        excel_records=report.records,
        generated_items=generated_items,
        failed_employees=failed_employees,
        decimal_places=cfg.decimal_places,
    )
    if not recon.passed:
        raise ValueError(f"Reconciliation failed: {'; '.join(recon.discrepancies)}")

    return zip_buffer.getvalue(), recon.model_dump()
