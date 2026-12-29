import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response

from core.config import Settings, get_settings
from core.security import (
    AuthenticatedUser,
    get_current_user,
    read_validated_upload,
    verify_company_access,
)
from schemas.payroll import (
    ApproveBatchRequest,
    CalculationPolicy,
    SaveMappingTemplateRequest,
)
from services.batch_service import (
    approve_batch,
    create_and_validate_batch,
    generate_batch_payslips,
    load_company_policy,
    revalidate_existing_batch,
)
from services.column_mapper import CANONICAL_FIELDS, map_columns
from services.excel_parser import (
    generate_sample_template_xlsx,
    list_sheets,
    parse_spreadsheet,
)
from services.storage_service import PrivateStorageService, StorageError
from services.supabase_client import SupabaseAPIError, SupabaseREST

router = APIRouter(prefix="/api/payroll", tags=["payroll"])


def _handle_supabase_error(exc: SupabaseAPIError) -> HTTPException:
    if exc.status_code in (401, 403):
        return HTTPException(status_code=exc.status_code, detail="Database permission error. Verify Supabase credentials and RLS policies.")
    if exc.status_code == 404:
        return HTTPException(status_code=404, detail="Required database table or record not found. Run migration 01_payroll_automation_upgrade.sql.")
    return HTTPException(status_code=500, detail=exc.message)


@router.get("/fields")
def get_canonical_fields():
    """Return canonical SlipStack payroll fields for frontend mapping UI."""
    return {"fields": CANONICAL_FIELDS}


@router.get("/template")
def download_template_xlsx():
    """Download a freshly generated, professional SlipStack Excel payroll template."""
    data = generate_sample_template_xlsx()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=SlipStack_Payroll_Template.xlsx"},
    )


@router.post("/inspect")
async def inspect_spreadsheet(
    file: UploadFile = File(...),
    company_id: str = Form(...),
    sheet_name: Optional[str] = Form(None),
    header_row: Optional[int] = Form(None),
    mapping_template_id: Optional[str] = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Step 3-4 helper: validate upload, inspect sheets, auto-detect header row, and propose column mapping."""
    verify_company_access(user, company_id, settings)
    filename, ext, content = await read_validated_upload(file, settings)

    try:
        sheets = list_sheets(content, ext)
        parsed = parse_spreadsheet(
            content=content,
            filename=filename,
            sheet_name=sheet_name,
            header_row_override=header_row,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db = SupabaseREST(settings, user.access_token)
    policy = load_company_policy(db, company_id)

    template_mapping = None
    if mapping_template_id:
        try:
            rows = db.select(
                "payroll_mapping_templates",
                {"id": f"eq.{mapping_template_id}", "company_id": f"eq.{company_id}", "select": "mapping_json"},
            )
            if rows:
                template_mapping = rows[0].get("mapping_json")
        except SupabaseAPIError:
            pass

    mapping_result = map_columns(
        headers=parsed.headers,
        saved_template_mapping=template_mapping,
        require_employee_id=policy.require_employee_id,
    )

    return {
        "filename": filename,
        "extension": ext,
        "file_size_bytes": len(content),
        "sheets": sheets,
        "selected_sheet": parsed.sheet_name,
        "header_row_number": parsed.header_row_number,
        "headers": parsed.headers,
        "column_letters": parsed.column_letters,
        "total_rows": len(parsed.rows),
        "skipped_empty_rows": parsed.skipped_empty_rows,
        "formula_summary": parsed.formula_summary,
        "sample_rows": parsed.sample_rows,
        "mapping": mapping_result.model_dump(),
        "policy": policy.model_dump(),
    }


@router.post("/smart-upload")
async def smart_upload_and_validate(
    file: UploadFile = File(...),
    company_id: str = Form(...),
    period_month: str = Form(...),
    period_year: int = Form(...),
    sheet_name: Optional[str] = Form(None),
    header_row: Optional[int] = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """
    Intelligent one-click endpoint: uploads Excel/CSV, auto-detects worksheet & header row,
    reuses saved company mapping template (if any) or intelligent auto-mapping, validates every row
    (handling employee-specific NA/optional components), and creates a ready batch in ONE call.
    """
    verify_company_access(user, company_id, settings)
    filename, ext, content = await read_validated_upload(file, settings)
    try:
        sheets = list_sheets(content, ext)
        result = create_and_validate_batch(
            settings=settings,
            user=user,
            company_id=company_id,
            period_month=period_month.strip(),
            period_year=period_year,
            filename=filename,
            ext=ext,
            content=content,
            sheet_name=sheet_name,
            header_row_override=header_row,
        )
        result["sheets"] = sheets
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.post("/batches")
async def create_batch(
    file: UploadFile = File(...),
    company_id: str = Form(...),
    period_month: str = Form(...),
    period_year: int = Form(...),
    sheet_name: Optional[str] = Form(None),
    header_row: Optional[int] = Form(None),
    mapping_json: Optional[str] = Form(None),
    mapping_template_id: Optional[str] = Form(None),
    idempotency_key: Optional[str] = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Upload payroll file, create batch record, calculate with Decimal, and run full validation engine."""
    verify_company_access(user, company_id, settings)
    filename, ext, content = await read_validated_upload(file, settings)

    manual_mapping = None
    if mapping_json:
        try:
            manual_mapping = json.loads(mapping_json)
            if not isinstance(manual_mapping, dict):
                raise ValueError("mapping_json must be a JSON object")
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid mapping_json payload")

    try:
        return create_and_validate_batch(
            settings=settings,
            user=user,
            company_id=company_id,
            period_month=period_month.strip(),
            period_year=period_year,
            filename=filename,
            ext=ext,
            content=content,
            sheet_name=sheet_name,
            header_row_override=header_row,
            manual_mapping=manual_mapping,
            mapping_template_id=mapping_template_id or None,
            idempotency_key=idempotency_key or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.get("/batches")
def list_batches(
    company_id: Optional[str] = Query(None),
    period_year: Optional[int] = Query(None),
    batch_status: Optional[str] = Query(None, alias="status"),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    db = SupabaseREST(settings, user.access_token)
    params: Dict[str, Any] = {
        "select": "*,companies(id,name)",
        "order": "created_at.desc",
        "limit": "100",
    }
    if company_id:
        verify_company_access(user, company_id, settings)
        params["company_id"] = f"eq.{company_id}"
    if period_year:
        params["period_year"] = f"eq.{period_year}"
    if batch_status:
        params["status"] = f"eq.{batch_status}"

    try:
        rows = db.select("payroll_batches", params)
        # Defensive in-app scoping in addition to RLS
        if not company_id and user.role not in {"super_admin", "admin"}:
            filtered = []
            for row in rows:
                try:
                    verify_company_access(user, row["company_id"], settings)
                    filtered.append(row)
                except HTTPException:
                    continue
            return {"batches": filtered}
        return {"batches": rows}
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


def _get_authorized_batch(batch_id: str, user: AuthenticatedUser, settings: Settings) -> tuple[dict, dict]:
    db = SupabaseREST(settings, user.access_token)
    rows = db.select("payroll_batches", {"id": f"eq.{batch_id}", "select": "*"})
    if not rows:
        raise HTTPException(status_code=404, detail="Payroll batch not found")
    batch = rows[0]
    company = verify_company_access(user, batch["company_id"], settings)
    return batch, company


@router.get("/batches/{batch_id}")
def get_batch_detail(
    batch_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, company = _get_authorized_batch(batch_id, user, settings)
        db = SupabaseREST(settings, user.access_token)
        employees = db.select(
            "payroll_batch_employees",
            {"batch_id": f"eq.{batch_id}", "select": "*", "order": "excel_row_number.asc"},
        )
        slips = db.select(
            "salary_slips",
            {"batch_id": f"eq.{batch_id}", "select": "id,employee_id,storage_path,gross_amount,total_deductions,net_amount,status,reconciled,created_at"},
        )
        audit_logs = db.select(
            "payroll_audit_logs",
            {"batch_id": f"eq.{batch_id}", "select": "*", "order": "created_at.desc", "limit": "50"},
        )
        return {
            "batch": batch,
            "company": company,
            "employees": employees,
            "slips": slips,
            "audit_logs": audit_logs,
        }
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.post("/batches/{batch_id}/revalidate")
def revalidate_batch(
    batch_id: str,
    payload: Dict[str, Any],
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, _ = _get_authorized_batch(batch_id, user, settings)
        manual_mapping = payload.get("mapping") or {}
        raw_overrides = payload.get("row_overrides") or {}
        parsed_overrides = {int(k): v for k, v in raw_overrides.items() if isinstance(v, dict)}
        return revalidate_existing_batch(settings, user, batch, manual_mapping, parsed_overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.post("/batches/{batch_id}/approve")
def approve_payroll_batch(
    batch_id: str,
    body: ApproveBatchRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, _ = _get_authorized_batch(batch_id, user, settings)
        updated = approve_batch(settings, user, batch, body.accepted_warnings, body.confirmation)
        return {"batch": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.post("/batches/{batch_id}/generate")
def generate_batch(
    batch_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, company = _get_authorized_batch(batch_id, user, settings)
        result = generate_batch_payslips(settings, user, batch, company)
        if result.get("already_completed"):
            storage = PrivateStorageService(settings, user.access_token)
            if batch.get("zip_storage_path"):
                result["zip_download_url"] = storage.create_signed_url(batch["zip_storage_path"])
            c_path = (batch.get("reconciliation_summary") or {}).get("combined_pdf_storage_path")
            if c_path:
                result["combined_pdf_download_url"] = storage.create_signed_url(c_path)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except StorageError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.get("/batches/{batch_id}/download-zip")
def download_batch_zip(
    batch_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, _ = _get_authorized_batch(batch_id, user, settings)
        zip_path = batch.get("zip_storage_path")
        if not zip_path:
            raise HTTPException(status_code=404, detail="ZIP archive is not available for this batch")
        storage = PrivateStorageService(settings, user.access_token)
        signed_url = storage.create_signed_url(zip_path)
        return {"url": signed_url, "expires_in": settings.signed_url_ttl_seconds}
    except StorageError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.get("/batches/{batch_id}/download-combined-pdf")
def download_batch_combined_pdf(
    batch_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    try:
        batch, _ = _get_authorized_batch(batch_id, user, settings)
        c_path = (batch.get("reconciliation_summary") or {}).get("combined_pdf_storage_path")
        if not c_path:
            c_path = f"{batch['company_id']}/{batch_id}/Combined_Payslips_{batch['period_month']}_{batch['period_year']}.pdf"
        storage = PrivateStorageService(settings, user.access_token)
        signed_url = storage.create_signed_url(c_path)
        return {"url": signed_url, "expires_in": settings.signed_url_ttl_seconds}
    except StorageError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.get("/slips/{slip_id}/download")
def download_single_slip(
    slip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    db = SupabaseREST(settings, user.access_token)
    try:
        rows = db.select("salary_slips", {"id": f"eq.{slip_id}", "select": "*"})
        if not rows:
            raise HTTPException(status_code=404, detail="Salary slip not found")
        slip = rows[0]
        verify_company_access(user, slip["company_id"], settings)
        storage_path = slip.get("storage_path")
        if not storage_path:
            raise HTTPException(status_code=404, detail="PDF file is not stored for this legacy slip")
        storage = PrivateStorageService(settings, user.access_token)
        signed_url = storage.create_signed_url(storage_path)
        return {"url": signed_url, "expires_in": settings.signed_url_ttl_seconds}
    except StorageError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


# --- Mapping Templates ---
@router.get("/templates")
def list_mapping_templates(
    company_id: str = Query(...),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    verify_company_access(user, company_id, settings)
    db = SupabaseREST(settings, user.access_token)
    try:
        rows = db.select(
            "payroll_mapping_templates",
            {"company_id": f"eq.{company_id}", "select": "*", "order": "updated_at.desc"},
        )
        return {"templates": rows}
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.post("/templates")
def save_mapping_template(
    body: SaveMappingTemplateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    verify_company_access(user, body.company_id, settings)
    db = SupabaseREST(settings, user.access_token)
    try:
        if body.is_default:
            db.update(
                "payroll_mapping_templates",
                {"company_id": f"eq.{body.company_id}"},
                {"is_default": False},
            )
        rows = db.insert(
            "payroll_mapping_templates",
            {
                "company_id": body.company_id,
                "template_name": body.template_name.strip(),
                "sheet_name": body.sheet_name,
                "header_row_hint": body.header_row_hint,
                "mapping_json": body.mapping_json,
                "is_default": body.is_default,
                "created_by": user.id,
            },
            upsert=True,
            on_conflict="company_id,template_name",
        )
        return {"template": rows[0] if rows else None}
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


@router.delete("/templates/{template_id}")
def delete_mapping_template(
    template_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    db = SupabaseREST(settings, user.access_token)
    try:
        rows = db.select("payroll_mapping_templates", {"id": f"eq.{template_id}", "select": "id,company_id"})
        if not rows:
            raise HTTPException(status_code=404, detail="Template not found")
        verify_company_access(user, rows[0]["company_id"], settings)
        db.delete("payroll_mapping_templates", {"id": f"eq.{template_id}"})
        return {"deleted": True}
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)


# --- Calculation Rules ---
@router.get("/rules/{company_id}")
def get_calculation_rules(
    company_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    verify_company_access(user, company_id, settings)
    db = SupabaseREST(settings, user.access_token)
    policy = load_company_policy(db, company_id)
    return {"policy": policy.model_dump()}


@router.put("/rules/{company_id}")
def update_calculation_rules(
    company_id: str,
    policy: CalculationPolicy,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    verify_company_access(user, company_id, settings)
    db = SupabaseREST(settings, user.access_token)
    try:
        rows = db.insert(
            "payroll_calculation_rules",
            {
                "company_id": company_id,
                "require_employee_id": policy.require_employee_id,
                "allow_negative_amounts": policy.allow_negative_amounts,
                "total_source_policy": policy.total_source_policy,
                "rounding_mode": policy.rounding_mode,
                "decimal_places": policy.decimal_places,
                "mismatch_tolerance": policy.mismatch_tolerance,
                "show_bank_details_on_slip": policy.show_bank_details_on_slip,
                "gratuity_treatment": policy.gratuity_treatment,
                "custom_earning_fields": policy.custom_earning_fields,
                "custom_deduction_fields": policy.custom_deduction_fields,
                "employer_contribution_fields": policy.employer_contribution_fields,
                "created_by": user.id,
            },
            upsert=True,
            on_conflict="company_id",
        )
        return {"policy": policy.model_dump(), "record": rows[0] if rows else None}
    except SupabaseAPIError as exc:
        raise _handle_supabase_error(exc)
