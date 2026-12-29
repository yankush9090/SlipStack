import logging

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from core.config import Settings, get_settings
from core.security import (
    AuthenticatedUser,
    get_current_user,
    read_validated_upload,
    verify_company_access,
)
from routers import auth, companies, payroll, users
from services.payroll_service import process_payroll_excel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

settings = get_settings()

app = FastAPI(title=settings.app_name, version=settings.app_version)

# Restricted CORS configured from CORS_ORIGINS env var
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.get("/")
def root():
    return {
        "message": "SlipStack Professional Payroll API is running",
        "version": settings.app_version,
    }


@app.post("/api/payroll/process")
async def process_payroll_legacy(
    file: UploadFile = File(...),
    company_id: str = Form(...),
    company_name: str = Form(None),
    company_address: str = Form(None),
    company_logo: str = Form(None),
    period_month: str = Form(None),
    period_year: int = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
):
    """
    Protected direct payroll processing endpoint (backward-compatible ZIP output)
    using the upgraded Decimal calculation, validation, PDF, and reconciliation engines.
    """
    company = verify_company_access(user, company_id, cfg)
    filename, _ext, file_content = await read_validated_upload(file, cfg)

    company_info = {
        "name": company_name or company.get("name"),
        "address": company_address if company_address is not None else company.get("address"),
        "logo_url": company_logo or company.get("logo_url"),
        "email": company.get("email"),
        "phone": company.get("phone"),
        "website": company.get("website"),
    }

    try:
        zip_content, recon = process_payroll_excel(
            file_content=file_content,
            filename=filename,
            company_info=company_info,
            period_month=period_month,
            period_year=period_year,
            settings=cfg,
        )
        return Response(
            content=zip_content,
            media_type="application/zip",
            headers={
                "Content-Disposition": "attachment; filename=SalarySlips.zip",
                "X-Reconciliation-Passed": str(recon["passed"]).lower(),
                "X-Generated-PDF-Count": str(recon["generated_pdf_count"]),
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


app.include_router(payroll.router)
app.include_router(auth.router)
app.include_router(companies.router)
app.include_router(users.router)
