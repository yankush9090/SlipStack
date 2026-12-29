import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from core.config import Settings
from core.security import (
    AuthenticatedUser,
    fetch_logo_bytes,
    validate_uploaded_spreadsheet,
    verify_company_access,
)
from main import app


def test_protected_endpoints_reject_unauthenticated_requests():
    client = TestClient(app)
    assert client.post("/api/payroll/process").status_code == 401
    assert client.post("/api/payroll/inspect").status_code == 401
    assert client.post("/api/payroll/smart-upload").status_code == 401
    assert client.get("/api/payroll/batches").status_code == 401
    assert client.get("/api/payroll/slips/fake-id/download").status_code == 401


def test_public_endpoints_and_template_download():
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert "SlipStack" in r.json()["message"]

    tpl = client.get("/api/payroll/template")
    assert tpl.status_code == 200
    assert tpl.content.startswith(b"PK\x03\x04")


def test_supabase_headers_handle_sb_secret_vs_jwt():
    s = Settings()
    s.supabase_service_key = "sb_secret_dummy_value"
    hdrs = s.supabase_admin_headers()
    assert hdrs["apikey"] == "sb_secret_dummy_value"
    assert "Authorization" not in hdrs

    s.supabase_service_key = "aaa.bbb.ccc"
    hdrs_jwt = s.supabase_admin_headers()
    assert hdrs_jwt["Authorization"] == "Bearer aaa.bbb.ccc"


def test_upload_magic_byte_and_extension_validation():
    with pytest.raises(HTTPException) as exc:
        validate_uploaded_spreadsheet("malware.exe", b"MZ\x90\x00")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        validate_uploaded_spreadsheet("fake.xlsx", b"not really a zip workbook")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        validate_uploaded_spreadsheet("binary.csv", b"col1,col2\n\x00\x01\x02")
    assert exc.value.status_code == 400


def test_ssrf_logo_fetch_blocks_internal_and_file_urls():
    assert fetch_logo_bytes("file:///etc/passwd") is None
    assert fetch_logo_bytes("http://127.0.0.1:8000/logo.png") is None
    assert fetch_logo_bytes("http://169.254.169.254/latest/meta-data/") is None


def test_hr_and_vendor_company_isolation(monkeypatch):
    s = Settings()
    s.supabase_url = "https://example.supabase.co"
    s.supabase_service_key = "sb_secret_test"

    class FakeResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data
        def json(self):
            return self._data

    def fake_rest_get(settings, path, access_token=None, params=None):
        if path == "companies":
            return FakeResp(200, [{"id": "comp-1", "name": "Acme", "created_by": "hr-owner", "is_paused": False}])
        if path == "vendor_companies":
            if params.get("vendor_id") == "eq.vendor-ok":
                return FakeResp(200, [{"company_id": "comp-1"}])
            return FakeResp(200, [])
        return FakeResp(404, [])

    monkeypatch.setattr("core.security._supabase_rest_get", fake_rest_get)

    hr_owner = AuthenticatedUser("hr-owner", "hr@a.com", "hr", "HR Owner", False, "tok")
    hr_other = AuthenticatedUser("hr-other", "hr2@b.com", "hr", "HR Other", False, "tok")
    vendor_ok = AuthenticatedUser("vendor-ok", "v@v.com", "vendor", "Vendor OK", False, "tok")
    vendor_bad = AuthenticatedUser("vendor-bad", "v2@v.com", "vendor", "Vendor Bad", False, "tok")
    admin = AuthenticatedUser("admin-1", "a@a.com", "admin", "Admin", False, "tok")

    assert verify_company_access(hr_owner, "comp-1", s)["id"] == "comp-1"
    assert verify_company_access(vendor_ok, "comp-1", s)["id"] == "comp-1"
    assert verify_company_access(admin, "comp-1", s)["id"] == "comp-1"

    with pytest.raises(HTTPException) as exc1:
        verify_company_access(hr_other, "comp-1", s)
    assert exc1.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        verify_company_access(vendor_bad, "comp-1", s)
    assert exc2.value.status_code == 403


def test_cors_does_not_allow_wildcard_origin():
    cors_mw = [m for m in app.user_middleware if "CORSMiddleware" in str(m.cls)]
    assert len(cors_mw) == 1
    origins = cors_mw[0].kwargs.get("allow_origins", [])
    assert "*" not in origins
