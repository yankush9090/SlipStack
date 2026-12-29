import datetime
import hashlib
import io
import logging
import zipfile
from decimal import Decimal
from typing import Any, Dict, List, Optional

from core.config import Settings
from core.security import AuthenticatedUser, fetch_logo_bytes, sanitize_filename
from schemas.payroll import (
    BatchStatus,
    CalculationBreakdown,
    CalculationPolicy,
    ParsedRow,
    ParsedSheet,
    ReconciliationReport,
    ValidatedEmployeeRecord,
    ValidationIssue,
    ValidationReport,
)
from services.column_mapper import map_columns
from services.excel_parser import parse_spreadsheet
from services.pdf_service import generate_payslip_pdf, merge_pdfs, validate_pdf_bytes
from services.reconciliation_service import reconcile_batch
from services.storage_service import PrivateStorageService
from services.supabase_client import SupabaseAPIError, SupabaseREST
from services.validation_engine import validate_payroll_sheet

logger = logging.getLogger("slipstack.batch")


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def load_company_policy(db: SupabaseREST, company_id: str) -> CalculationPolicy:
    try:
        rows = db.select(
            "payroll_calculation_rules",
            {"company_id": f"eq.{company_id}", "select": "*"},
        )
        if rows:
            r = rows[0]
            return CalculationPolicy(
                require_employee_id=bool(r.get("require_employee_id", True)),
                allow_negative_amounts=bool(r.get("allow_negative_amounts", False)),
                total_source_policy=r.get("total_source_policy", "flag_mismatch"),
                rounding_mode=r.get("rounding_mode", "ROUND_HALF_UP"),
                decimal_places=int(r.get("decimal_places", 2)),
                mismatch_tolerance=str(r.get("mismatch_tolerance", "1.00")),
                show_bank_details_on_slip=bool(r.get("show_bank_details_on_slip", True)),
                gratuity_treatment=r.get("gratuity_treatment", "employee_deduction"),
                custom_earning_fields=list(r.get("custom_earning_fields") or []),
                custom_deduction_fields=list(r.get("custom_deduction_fields") or []),
                employer_contribution_fields=list(r.get("employer_contribution_fields") or []),
            )
    except SupabaseAPIError as exc:
        logger.debug("Using default calculation policy (rules table status=%s)", exc.status_code)
    return CalculationPolicy()


def write_audit_log(
    db: SupabaseREST,
    company_id: str,
    actor_id: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    details: Optional[dict] = None,
) -> None:
    try:
        db.insert(
            "payroll_audit_logs",
            {
                "company_id": company_id,
                "batch_id": batch_id,
                "actor_id": actor_id,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "action": action,
                "details": details or {},
            },
        )
    except Exception as exc:
        logger.warning("Audit log write skipped: %s", exc.__class__.__name__)


def _summary_from_report(report: ValidationReport) -> dict:
    return {
        "total_employees": report.total_employees,
        "valid_employees": report.valid_employees,
        "warning_employees": report.warning_employees,
        "invalid_employees": report.invalid_employees,
        "duplicate_records": report.duplicate_records,
        "missing_fields": report.missing_fields,
        "financial_mismatches": report.financial_mismatches,
        "formula_errors": report.formula_errors,
        "error_count": report.error_count,
        "warning_count": report.warning_count,
        "info_count": report.info_count,
        "total_gross": report.total_gross,
        "total_deductions": report.total_deductions,
        "total_net": report.total_net,
        "total_employer_contributions": report.total_employer_contributions,
        "can_approve": report.can_approve,
        "requires_warning_ack": report.requires_warning_ack,
        "auto_mapping_confident": report.auto_mapping_confident,
        "detected_earning_columns": report.detected_earning_columns,
        "detected_deduction_columns": report.detected_deduction_columns,
        "excluded_employer_columns": report.excluded_employer_columns,
        "unknown_review_columns": report.unknown_review_columns,
        "not_applicable_count": report.not_applicable_count,
        "issues": [i.model_dump() for i in report.issues],
    }


def _reconstruct_records_from_db(batch_emp_rows: List[Dict[str, Any]]) -> List[ValidatedEmployeeRecord]:
    records: List[ValidatedEmployeeRecord] = []
    for row in batch_emp_rows:
        calc_dict = row.get("calculation_breakdown") or {}
        issues_raw = row.get("validation_issues") or []
        records.append(
            ValidatedEmployeeRecord(
                excel_row_number=int(row["excel_row_number"]),
                employee_code=row.get("employee_code"),
                employee_name=row.get("employee_name"),
                normalized_data=row.get("normalized_data") or {},
                raw_data=row.get("raw_data") or {},
                calculation=CalculationBreakdown(**calc_dict) if calc_dict else CalculationBreakdown(),
                status=row.get("validation_status", "valid"),
                issues=[ValidationIssue(**i) for i in issues_raw],
            )
        )
    records.sort(key=lambda r: r.excel_row_number)
    return records


def create_and_validate_batch(
    settings: Settings,
    user: AuthenticatedUser,
    company_id: str,
    period_month: str,
    period_year: int,
    filename: str,
    ext: str,
    content: bytes,
    sheet_name: Optional[str] = None,
    header_row_override: Optional[int] = None,
    manual_mapping: Optional[Dict[str, Optional[str]]] = None,
    mapping_template_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> dict:
    db = SupabaseREST(settings, user.access_token)
    file_hash = compute_sha256(content)

    # Idempotency check: return existing batch if same idempotency_key already exists
    if idempotency_key:
        existing = db.select(
            "payroll_batches",
            {"idempotency_key": f"eq.{idempotency_key}", "company_id": f"eq.{company_id}", "select": "*"},
        )
        if existing:
            batch = existing[0]
            emp_rows = db.select(
                "payroll_batch_employees",
                {"batch_id": f"eq.{batch['id']}", "select": "*", "order": "excel_row_number.asc"},
            )
            return {"batch": batch, "employees": emp_rows, "duplicate_request": True}

    policy = load_company_policy(db, company_id)

    # Optional saved template mapping (auto-load company's default template when none supplied)
    template_mapping = None
    if mapping_template_id:
        tpl_rows = db.select(
            "payroll_mapping_templates",
            {"id": f"eq.{mapping_template_id}", "company_id": f"eq.{company_id}", "select": "mapping_json"},
        )
        if tpl_rows:
            template_mapping = tpl_rows[0].get("mapping_json")
    elif not manual_mapping:
        try:
            tpl_rows = db.select(
                "payroll_mapping_templates",
                {"company_id": f"eq.{company_id}", "is_default": "eq.true", "select": "id,mapping_json", "limit": "1"},
            )
            if tpl_rows:
                mapping_template_id = tpl_rows[0].get("id")
                template_mapping = tpl_rows[0].get("mapping_json")
        except SupabaseAPIError:
            pass

    sheet = parse_spreadsheet(
        content=content,
        filename=filename,
        sheet_name=sheet_name,
        header_row_override=header_row_override,
    )
    mapping_result = map_columns(
        headers=sheet.headers,
        saved_template_mapping=template_mapping,
        manual_mapping=manual_mapping,
        require_employee_id=policy.require_employee_id,
    )
    validation_report = validate_payroll_sheet(sheet, mapping_result, policy)

    batch_status = (
        BatchStatus.READY_FOR_APPROVAL.value
        if validation_report.can_approve
        else BatchStatus.VALIDATION_FAILED.value
    )

    batch_payload = {
        "company_id": company_id,
        "uploaded_by": user.id,
        "period_month": period_month,
        "period_year": period_year,
        "original_filename": sanitize_filename(filename),
        "file_extension": ext,
        "file_size_bytes": len(content),
        "file_sha256": file_hash,
        "sheet_name": sheet.sheet_name,
        "header_row_index": sheet.header_row_number,
        "mapping_template_id": mapping_template_id,
        "column_mapping": mapping_result.mapping,
        "total_employees": validation_report.total_employees,
        "valid_employees": validation_report.valid_employees,
        "invalid_employees": validation_report.invalid_employees,
        "total_gross": validation_report.total_gross,
        "total_deductions": validation_report.total_deductions,
        "total_net": validation_report.total_net,
        "status": batch_status,
        "approval_status": "pending",
        "validation_summary": _summary_from_report(validation_report),
        "idempotency_key": idempotency_key,
    }

    batch = db.insert("payroll_batches", batch_payload)[0]
    batch_id = batch["id"]

    # Insert audited per-row employee records in chunked batches
    emp_payloads = [
        {
            "batch_id": batch_id,
            "company_id": company_id,
            "excel_row_number": rec.excel_row_number,
            "employee_code": rec.employee_code,
            "employee_name": rec.employee_name,
            "raw_data": rec.raw_data,
            "normalized_data": rec.normalized_data,
            "calculation_breakdown": rec.calculation.model_dump(),
            "validation_status": rec.status,
            "validation_issues": [i.model_dump() for i in rec.issues],
            "gross_amount": rec.calculation.effective_gross,
            "total_deductions": rec.calculation.effective_deductions,
            "net_amount": rec.calculation.effective_net,
        }
        for rec in validation_report.records
    ]

    inserted_rows: List[Dict[str, Any]] = []
    for i in range(0, len(emp_payloads), 100):
        inserted_rows.extend(db.insert("payroll_batch_employees", emp_payloads[i : i + 100]))

    write_audit_log(
        db=db,
        company_id=company_id,
        batch_id=batch_id,
        actor_id=user.id,
        entity_type="payroll_batch",
        entity_id=batch_id,
        action="batch_uploaded_and_validated",
        details={
            "filename": batch["original_filename"],
            "period": f"{period_month} {period_year}",
            "total_employees": validation_report.total_employees,
            "error_count": validation_report.error_count,
            "warning_count": validation_report.warning_count,
        },
    )

    return {
        "batch": batch,
        "mapping": mapping_result.model_dump(),
        "validation_report": validation_report.model_dump(),
        "employees": inserted_rows,
        "headers": sheet.headers,
        "policy": policy.model_dump(),
    }


def revalidate_existing_batch(
    settings: Settings,
    user: AuthenticatedUser,
    batch: Dict[str, Any],
    manual_mapping: Dict[str, Optional[str]],
    row_overrides: Optional[Dict[int, Dict[str, Any]]] = None,
) -> dict:
    """Re-run mapping, calculation, and validation using stored raw Excel rows without re-uploading."""
    db = SupabaseREST(settings, user.access_token)
    batch_id = batch["id"]
    company_id = batch["company_id"]

    if batch.get("status") in {BatchStatus.PROCESSING.value, BatchStatus.COMPLETED.value}:
        raise ValueError("Cannot revalidate a batch that is already processing or completed.")

    policy = load_company_policy(db, company_id)
    emp_rows = db.select(
        "payroll_batch_employees",
        {"batch_id": f"eq.{batch_id}", "select": "*", "order": "excel_row_number.asc"},
    )
    if not emp_rows:
        raise ValueError("No stored employee rows found for this batch.")

    headers: List[str] = []
    parsed_rows: List[ParsedRow] = []
    for er in emp_rows:
        raw = dict(er.get("raw_data") or {})
        rn = int(er["excel_row_number"])
        if row_overrides and rn in row_overrides:
            raw.update(row_overrides[rn])
        for k in raw.keys():
            if k not in headers:
                headers.append(k)
        parsed_rows.append(ParsedRow(excel_row_number=rn, raw_cells=raw, formula_cells={}))

    sheet = ParsedSheet(
        sheet_name=batch.get("sheet_name") or "Sheet1",
        header_row_number=int(batch.get("header_row_index") or 1),
        headers=headers,
        column_letters={},
        rows=parsed_rows,
        total_raw_rows=len(parsed_rows),
        skipped_empty_rows=0,
    )
    mapping_result = map_columns(
        headers=headers,
        manual_mapping=manual_mapping,
        require_employee_id=policy.require_employee_id,
    )
    validation_report = validate_payroll_sheet(sheet, mapping_result, policy)

    new_status = (
        BatchStatus.READY_FOR_APPROVAL.value
        if validation_report.can_approve
        else BatchStatus.VALIDATION_FAILED.value
    )

    updated_batch = db.update(
        "payroll_batches",
        {"id": f"eq.{batch_id}"},
        {
            "column_mapping": mapping_result.mapping,
            "total_employees": validation_report.total_employees,
            "valid_employees": validation_report.valid_employees,
            "invalid_employees": validation_report.invalid_employees,
            "total_gross": validation_report.total_gross,
            "total_deductions": validation_report.total_deductions,
            "total_net": validation_report.total_net,
            "status": new_status,
            "approval_status": "pending",
            "approved_by": None,
            "approved_at": None,
            "validation_summary": _summary_from_report(validation_report),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
    )[0]

    # Update each row cleanly
    id_by_row = {int(er["excel_row_number"]): er["id"] for er in emp_rows}
    updated_employees: List[Dict[str, Any]] = []
    for rec in validation_report.records:
        er_id = id_by_row.get(rec.excel_row_number)
        if not er_id:
            continue
        upd = db.update(
            "payroll_batch_employees",
            {"id": f"eq.{er_id}"},
            {
                "employee_code": rec.employee_code,
                "employee_name": rec.employee_name,
                "raw_data": rec.raw_data,
                "normalized_data": rec.normalized_data,
                "calculation_breakdown": rec.calculation.model_dump(),
                "validation_status": rec.status,
                "validation_issues": [i.model_dump() for i in rec.issues],
                "gross_amount": rec.calculation.effective_gross,
                "total_deductions": rec.calculation.effective_deductions,
                "net_amount": rec.calculation.effective_net,
            },
        )
        if upd:
            updated_employees.append(upd[0])

    write_audit_log(
        db=db,
        company_id=company_id,
        batch_id=batch_id,
        actor_id=user.id,
        entity_type="payroll_batch",
        entity_id=batch_id,
        action="batch_revalidated",
        details={
            "error_count": validation_report.error_count,
            "warning_count": validation_report.warning_count,
        },
    )

    return {
        "batch": updated_batch,
        "mapping": mapping_result.model_dump(),
        "validation_report": validation_report.model_dump(),
        "employees": updated_employees,
        "headers": headers,
        "policy": policy.model_dump(),
    }


def approve_batch(
    settings: Settings,
    user: AuthenticatedUser,
    batch: Dict[str, Any],
    accepted_warnings: List[str],
    confirmation: bool,
) -> Dict[str, Any]:
    if not confirmation:
        raise ValueError("Explicit approval confirmation is required.")

    summary = batch.get("validation_summary") or {}
    if summary.get("error_count", 0) > 0:
        raise ValueError("Cannot approve a payroll batch while blocking ERROR issues remain.")

    warning_count = int(summary.get("warning_count", 0))
    if warning_count > 0 and not accepted_warnings:
        raise ValueError("All validation warnings must be explicitly reviewed and accepted before approval.")

    if batch.get("status") == BatchStatus.COMPLETED.value:
        return batch

    db = SupabaseREST(settings, user.access_token)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    updated = db.update(
        "payroll_batches",
        {"id": f"eq.{batch['id']}"},
        {
            "status": BatchStatus.APPROVED.value,
            "approval_status": "approved",
            "approved_by": user.id,
            "approved_at": now_iso,
            "accepted_warnings": accepted_warnings,
            "updated_at": now_iso,
        },
    )[0]

    # Auto-save approved company-specific column mapping for future one-click uploads
    col_mapping = batch.get("column_mapping") or {}
    if col_mapping:
        try:
            existing_tpl = db.select(
                "payroll_mapping_templates",
                {
                    "company_id": f"eq.{batch['company_id']}",
                    "template_name": "eq.Auto-Saved Default",
                    "select": "id",
                },
            )
            tpl_payload = {
                "company_id": batch["company_id"],
                "template_name": "Auto-Saved Default",
                "sheet_name": batch.get("sheet_name"),
                "header_row_hint": batch.get("header_row_index"),
                "mapping_json": col_mapping,
                "is_default": True,
                "created_by": user.id,
            }
            if existing_tpl:
                db.update(
                    "payroll_mapping_templates",
                    {"id": f"eq.{existing_tpl[0]['id']}"},
                    tpl_payload,
                )
            else:
                db.insert("payroll_mapping_templates", tpl_payload)
        except Exception as exc:
            logger.debug("Auto-saving mapping template skipped: %s", exc.__class__.__name__)

    write_audit_log(
        db=db,
        company_id=batch["company_id"],
        batch_id=batch["id"],
        actor_id=user.id,
        entity_type="payroll_batch",
        entity_id=batch["id"],
        action="batch_approved",
        details={"accepted_warnings": accepted_warnings},
    )
    return updated


def generate_batch_payslips(
    settings: Settings,
    user: AuthenticatedUser,
    batch: Dict[str, Any],
    company: Dict[str, Any],
) -> dict:
    """
    Generate, validate, store in private Supabase Storage, reconcile, and persist salary slips.
    Idempotent: if batch is already 'completed', returns existing reconciliation & download paths
    without duplicating employees or slips.
    """
    db = SupabaseREST(settings, user.access_token)
    storage = PrivateStorageService(settings, user.access_token)
    batch_id = batch["id"]
    company_id = batch["company_id"]

    if batch.get("status") == BatchStatus.COMPLETED.value:
        return {
            "batch": batch,
            "reconciliation": batch.get("reconciliation_summary") or {},
            "already_completed": True,
        }

    if batch.get("approval_status") != "approved":
        raise ValueError("Payroll batch must be explicitly approved before generating payslips.")

    policy = load_company_policy(db, company_id)

    # Transition to processing
    db.update(
        "payroll_batches",
        {"id": f"eq.{batch_id}"},
        {
            "status": BatchStatus.PROCESSING.value,
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
    )

    try:
        emp_rows = db.select(
            "payroll_batch_employees",
            {"batch_id": f"eq.{batch_id}", "select": "*", "order": "excel_row_number.asc"},
        )
        records = _reconstruct_records_from_db(emp_rows)
        row_id_by_excel_row = {int(r["excel_row_number"]): r["id"] for r in emp_rows}

        # Fetch company logo ONCE per batch with SSRF validation
        logo_bytes = fetch_logo_bytes(company.get("logo_url"), settings)
        gen_dt = datetime.datetime.now(datetime.timezone.utc)
        period_month = str(batch["period_month"])
        period_year = int(batch["period_year"])

        # Pre-load existing employees & slips for this batch to eliminate N+1 queries and ON CONFLICT mismatch
        existing_emps = db.select(
            "employees",
            {"company_id": f"eq.{company_id}", "select": "id,employee_code"},
        )
        emp_uuid_by_code: Dict[str, str] = {
            str(e["employee_code"]).strip().lower(): e["id"]
            for e in existing_emps
            if e.get("employee_code")
        }

        existing_slips = db.select(
            "salary_slips",
            {"batch_id": f"eq.{batch_id}", "select": "id,employee_id"},
        )
        slip_id_by_emp_uuid: Dict[str, str] = {
            str(s["employee_id"]): s["id"]
            for s in existing_slips
            if s.get("employee_id")
        }

        zip_buffer = io.BytesIO()
        individual_pdfs: List[bytes] = []
        individual_slips: List[Dict[str, Any]] = []
        generated_items: List[Dict[str, Any]] = []
        failed_employees: List[Dict[str, Any]] = []

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for rec in records:
                try:
                    # 1. Upsert employee record safely without duplicates
                    code_clean = (rec.employee_code or "").strip()
                    nd = rec.normalized_data or {}
                    emp_payload = {
                        "company_id": company_id,
                        "employee_code": code_clean or None,
                        "full_name": rec.employee_name or "",
                        "designation": nd.get("designation"),
                        "department": nd.get("department"),
                        "location": nd.get("location"),
                        "joining_date": nd.get("date_of_joining"),
                        "email": nd.get("email"),
                        "uan": nd.get("uan"),
                        "pf_no": nd.get("pf_no"),
                        "esic_no": nd.get("esic_no"),
                        "bank_details": {
                            "bank_name": nd.get("bank_name"),
                            "account_no": nd.get("bank_account_no"),
                            "ifsc_code": nd.get("ifsc_code"),
                        },
                        "updated_at": gen_dt.isoformat(),
                    }
                    existing_uuid = emp_uuid_by_code.get(code_clean.lower()) if code_clean else None
                    if existing_uuid:
                        db.update("employees", {"id": f"eq.{existing_uuid}"}, emp_payload)
                        emp_uuid = existing_uuid
                    else:
                        inserted_emp = db.insert("employees", emp_payload)[0]
                        emp_uuid = inserted_emp["id"]
                        if code_clean:
                            emp_uuid_by_code[code_clean.lower()] = emp_uuid

                    # 2. Generate & validate PDF
                    pdf_bytes = generate_payslip_pdf(
                        record=rec,
                        company_info=company,
                        period_month=period_month,
                        period_year=period_year,
                        logo_bytes=logo_bytes,
                        policy=policy,
                        generated_at=gen_dt,
                    )
                    is_valid, page_count, pdf_err = validate_pdf_bytes(pdf_bytes)
                    if not is_valid:
                        raise RuntimeError(pdf_err or "Invalid PDF generated")

                    safe_id = sanitize_filename(code_clean or f"row_{rec.excel_row_number}")
                    pdf_filename = f"Payslip_{safe_id}_{period_month}_{period_year}.pdf"
                    storage_path = f"{company_id}/{batch_id}/{pdf_filename}"

                    # 3. Upload PDF permanently to private Supabase Storage
                    storage.upload_bytes(storage_path, pdf_bytes, content_type="application/pdf")

                    # 4. Append to bulk ZIP & combined PDF list
                    zf.writestr(pdf_filename, pdf_bytes)
                    individual_pdfs.append(pdf_bytes)

                    # 5. Update batch_employee row
                    batch_emp_id = row_id_by_excel_row.get(rec.excel_row_number)
                    if batch_emp_id:
                        db.update(
                            "payroll_batch_employees",
                            {"id": f"eq.{batch_emp_id}"},
                            {
                                "employee_id": emp_uuid,
                                "pdf_storage_path": storage_path,
                                "pdf_validated": True,
                                "pdf_size_bytes": len(pdf_bytes),
                            },
                        )

                    # 6. Save salary_slip safely (UPDATE if already exists for this batch+employee, else INSERT)
                    # Avoids PostgreSQL 42P10 error on partial unique indexes.
                    slip_payload = {
                        "company_id": company_id,
                        "employee_id": emp_uuid,
                        "batch_id": batch_id,
                        "batch_employee_id": batch_emp_id,
                        "generated_by": user.id,
                        "period_month": period_month,
                        "period_year": period_year,
                        "gross_amount": rec.calculation.effective_gross,
                        "total_deductions": rec.calculation.effective_deductions,
                        "net_amount": rec.calculation.effective_net,
                        "status": "generated",
                        "slip_type": "employee",
                        "storage_path": storage_path,
                        "calculation_snapshot": rec.calculation.model_dump(),
                        "reconciled": False,
                        "expires_at": (gen_dt + datetime.timedelta(days=settings.slip_retention_days)).isoformat(),
                    }
                    existing_slip_id = slip_id_by_emp_uuid.get(emp_uuid)
                    if existing_slip_id:
                        slip_row = db.update("salary_slips", {"id": f"eq.{existing_slip_id}"}, slip_payload)[0]
                    else:
                        slip_row = db.insert("salary_slips", slip_payload)[0]
                        slip_id_by_emp_uuid[emp_uuid] = slip_row["id"]

                    slip_signed_url = None
                    try:
                        slip_signed_url = storage.create_signed_url(storage_path)
                    except Exception:
                        pass

                    individual_slips.append({
                        "slip_id": slip_row["id"],
                        "employee_code": code_clean,
                        "employee_name": rec.employee_name,
                        "gross_amount": rec.calculation.effective_gross,
                        "total_deductions": rec.calculation.effective_deductions,
                        "net_amount": rec.calculation.effective_net,
                        "components": list((rec.calculation.earnings or {}).keys()),
                        "download_url": slip_signed_url,
                    })

                    generated_items.append({
                        "employee_id": emp_uuid,
                        "employee_code": code_clean,
                        "storage_path": storage_path,
                        "pdf_validated": True,
                        "page_count": page_count,
                        "gross_amount": rec.calculation.effective_gross,
                        "total_deductions": rec.calculation.effective_deductions,
                        "net_amount": rec.calculation.effective_net,
                    })
                except Exception as emp_err:
                    logger.warning("Failed generating slip for row %s: %s", rec.excel_row_number, emp_err.__class__.__name__)
                    failed_employees.append({
                        "excel_row_number": rec.excel_row_number,
                        "employee_code": rec.employee_code,
                        "employee_name": rec.employee_name,
                        "error": str(emp_err),
                    })

        # 7. Run mandatory reconciliation BEFORE marking completed
        recon: ReconciliationReport = reconcile_batch(
            excel_records=records,
            generated_items=generated_items,
            failed_employees=failed_employees,
            tolerance=Decimal("0.00"),
            decimal_places=policy.decimal_places,
        )

        zip_bytes = zip_buffer.getvalue()
        zip_path = f"{company_id}/{batch_id}/SalarySlips_{period_month}_{period_year}.zip"
        storage.upload_bytes(zip_path, zip_bytes, content_type="application/zip")

        combined_pdf_path: Optional[str] = None
        combined_pdf_signed_url: Optional[str] = None
        if individual_pdfs:
            combined_bytes = merge_pdfs(individual_pdfs)
            c_ok, _, c_err = validate_pdf_bytes(combined_bytes)
            if not c_ok:
                raise RuntimeError(f"Combined PDF validation failed: {c_err}")
            combined_pdf_path = f"{company_id}/{batch_id}/Combined_Payslips_{period_month}_{period_year}.pdf"
            storage.upload_bytes(combined_pdf_path, combined_bytes, content_type="application/pdf")
            combined_pdf_signed_url = storage.create_signed_url(combined_pdf_path)

        recon_payload = recon.model_dump()
        if combined_pdf_path:
            recon_payload["combined_pdf_storage_path"] = combined_pdf_path

        # Mark slips reconciled if reconciliation passed
        if recon.passed:
            db.update("salary_slips", {"batch_id": f"eq.{batch_id}"}, {"reconciled": True})

        # Attempt atomic RPC finalization; fall back to direct update if RPC isn't installed yet
        try:
            db.rpc(
                "finalize_payroll_batch",
                {
                    "p_batch_id": batch_id,
                    "p_generated_pdf_count": recon.generated_pdf_count,
                    "p_zip_storage_path": zip_path,
                    "p_reconciliation_summary": recon_payload,
                    "p_reconciled": recon.passed,
                },
            )
            final_batch = db.select("payroll_batches", {"id": f"eq.{batch_id}", "select": "*"})[0]
        except SupabaseAPIError:
            final_batch = db.update(
                "payroll_batches",
                {"id": f"eq.{batch_id}"},
                {
                    "generated_pdf_count": recon.generated_pdf_count,
                    "zip_storage_path": zip_path,
                    "reconciliation_summary": recon_payload,
                    "status": BatchStatus.COMPLETED.value if recon.passed else BatchStatus.FAILED.value,
                    "error_message": None if recon.passed else "Reconciliation check failed",
                    "completed_at": gen_dt.isoformat() if recon.passed else None,
                    "updated_at": gen_dt.isoformat(),
                },
            )[0]

        write_audit_log(
            db=db,
            company_id=company_id,
            batch_id=batch_id,
            actor_id=user.id,
            entity_type="payroll_batch",
            entity_id=batch_id,
            action="batch_completed" if recon.passed else "batch_reconciliation_failed",
            details={
                "generated_pdf_count": recon.generated_pdf_count,
                "reconciliation_passed": recon.passed,
                "discrepancies": recon.discrepancies,
            },
        )

        zip_signed_url = storage.create_signed_url(zip_path)
        return {
            "batch": final_batch,
            "reconciliation": recon_payload,
            "zip_download_url": zip_signed_url,
            "combined_pdf_download_url": combined_pdf_signed_url,
            "individual_slips": individual_slips,
            "already_completed": False,
        }
    except Exception as exc:
        logger.error("Batch %s processing failed: %s", batch_id, exc.__class__.__name__)
        db.update(
            "payroll_batches",
            {"id": f"eq.{batch_id}"},
            {
                "status": BatchStatus.FAILED.value,
                "error_message": str(exc)[:500],
                "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            },
        )
        write_audit_log(
            db=db,
            company_id=company_id,
            batch_id=batch_id,
            actor_id=user.id,
            entity_type="payroll_batch",
            entity_id=batch_id,
            action="batch_failed",
            details={"error": str(exc)[:300]},
        )
        raise
