import io
import ipaddress
import logging
import os
import re
import socket
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, Optional
from urllib.parse import urlparse

import jwt
import requests
from fastapi import Depends, Header, HTTPException, UploadFile, status
from jwt import PyJWKClient
from PIL import Image as PILImage

from core.config import Settings, get_settings

logger = logging.getLogger("slipstack.security")

ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".csv"}
XLSX_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

_jwks_client_cache: dict[str, PyJWKClient] = {}


@dataclass
class AuthenticatedUser:
    id: str
    email: str
    role: str
    full_name: str
    is_paused: bool
    access_token: str


def _get_jwks_client(supabase_url: str) -> PyJWKClient:
    jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
    if jwks_url not in _jwks_client_cache:
        _jwks_client_cache[jwks_url] = PyJWKClient(jwks_url, cache_keys=True)
    return _jwks_client_cache[jwks_url]


def decode_supabase_jwt(token: str, settings: Settings) -> dict:
    """Verify a Supabase access token via JWKS (asymmetric), HS256 secret, or Auth API fallback."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = unverified_header.get("alg", "")
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token",
        )

    # 1. Symmetric HS256 verification when SUPABASE_JWT_SECRET is configured
    if alg.startswith("HS") and settings.supabase_jwt_secret:
        try:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=[alg],
                audience="authenticated",
                options={"require": ["sub", "exp"]},
            )
        except jwt.PyJWTError as exc:
            logger.debug("HS JWT decode failed: %s", exc.__class__.__name__)

    # 2. Asymmetric verification (RS256/ES256) via Supabase JWKS
    if alg in {"RS256", "ES256", "RS384", "ES384"} and settings.supabase_url:
        try:
            client = _get_jwks_client(settings.supabase_url)
            signing_key = client.get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
                options={"require": ["sub", "exp"]},
            )
        except Exception as exc:
            logger.debug("JWKS decode failed: %s", exc.__class__.__name__)

    # 3. Authoritative fallback: ask Supabase Auth /auth/v1/user using the user's token
    if settings.supabase_url and (settings.supabase_anon_key or settings.supabase_service_key):
        try:
            resp = requests.get(
                f"{settings.supabase_url}/auth/v1/user",
                headers=settings.supabase_user_headers(token),
                timeout=settings.http_timeout_seconds,
            )
            if resp.status_code == 200:
                user_data = resp.json()
                if user_data.get("id"):
                    return {
                        "sub": user_data["id"],
                        "email": user_data.get("email", ""),
                        "role": user_data.get("role", "authenticated"),
                        "user_metadata": user_data.get("user_metadata", {}),
                    }
        except requests.RequestException as exc:
            logger.warning("Supabase /auth/v1/user check failed: %s", exc.__class__.__name__)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
    )


def _supabase_rest_get(
    settings: Settings,
    path: str,
    access_token: Optional[str] = None,
    params: Optional[dict] = None,
) -> requests.Response:
    """Query Supabase REST preferring service key if configured, or falling back to user JWT."""
    url = f"{settings.supabase_url}/rest/v1/{path.lstrip('/')}"
    # If caller token is provided, user headers work cleanly under RLS even if sb_secret is unavailable.
    headers = (
        settings.supabase_user_headers(access_token)
        if access_token
        else settings.supabase_admin_headers()
    )
    resp = requests.get(url, headers=headers, params=params, timeout=settings.http_timeout_seconds)
    if resp.status_code in (401, 403) and access_token and settings.supabase_service_key:
        resp = requests.get(
            url,
            headers=settings.supabase_admin_headers(),
            params=params,
            timeout=settings.http_timeout_seconds,
        )
    return resp


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization Bearer token is required",
        )
    token = authorization.split(" ", 1)[1].strip()
    claims = decode_supabase_jwt(token, settings)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
        )

    # Fetch authoritative profile (role & is_paused) from Supabase
    role = ""
    full_name = ""
    is_paused = False
    if settings.supabase_url:
        try:
            resp = _supabase_rest_get(
                settings,
                "profiles",
                access_token=token,
                params={"id": f"eq.{user_id}", "select": "id,role,full_name,is_paused"},
            )
            if resp.status_code == 400:
                # Live DB may not yet have `is_paused` before migration 01 is applied
                resp = _supabase_rest_get(
                    settings,
                    "profiles",
                    access_token=token,
                    params={"id": f"eq.{user_id}", "select": "id,role,full_name"},
                )
            if resp.status_code == 200:
                rows = resp.json()
                if rows:
                    row = rows[0]
                    role = str(row.get("role") or "").strip().lower()
                    full_name = str(row.get("full_name") or "").strip()
                    is_paused = bool(row.get("is_paused", False))
            else:
                logger.warning("Profile lookup returned status %s", resp.status_code)
        except requests.RequestException as exc:
            logger.warning("Profile lookup error: %s", exc.__class__.__name__)

    if not role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User profile or role could not be verified",
        )

    if is_paused:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is currently suspended",
        )

    return AuthenticatedUser(
        id=user_id,
        email=str(claims.get("email") or ""),
        role=role,
        full_name=full_name,
        is_paused=is_paused,
        access_token=token,
    )


def verify_company_access(
    user: AuthenticatedUser,
    company_id: str,
    settings: Settings,
) -> dict:
    """Verify the authenticated user is authorized for the given company and return the company row."""
    if not company_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="company_id is required",
        )

    # Fetch company record
    resp = _supabase_rest_get(
        settings,
        "companies",
        access_token=user.access_token,
        params={"id": f"eq.{company_id}", "select": "*"},
    )
    if resp.status_code != 200 or not resp.json():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found or access denied",
        )
    company = resp.json()[0]

    if company.get("is_paused") and user.role not in {"super_admin", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company account is currently paused",
        )

    if user.role in {"super_admin", "admin"}:
        return company

    if user.role == "hr":
        if str(company.get("created_by")) != str(user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="HR user is not authorized for this company",
            )
        return company

    if user.role == "vendor":
        vc_resp = _supabase_rest_get(
            settings,
            "vendor_companies",
            access_token=user.access_token,
            params={
                "vendor_id": f"eq.{user.id}",
                "company_id": f"eq.{company_id}",
                "select": "company_id",
            },
        )
        if vc_resp.status_code != 200 or not vc_resp.json():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Vendor is not linked to this company",
            )
        return company

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient role permissions",
    )


def require_admin(user: AuthenticatedUser) -> AuthenticatedUser:
    if user.role not in {"super_admin", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return user


def sanitize_filename(filename: str, fallback: str = "upload") -> str:
    base = os.path.basename(filename or fallback)
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or fallback


def validate_uploaded_spreadsheet(
    filename: str,
    content: bytes,
    settings: Optional[Settings] = None,
) -> str:
    """Validate extension, size, and file signature (magic bytes). Returns lowercase extension."""
    cfg = settings or get_settings()
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a filename",
        )

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Allowed: .xlsx, .xls, .csv",
        )

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    if len(content) > cfg.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {cfg.max_upload_size_mb} MB",
        )

    if ext == ".xlsx":
        if not content.startswith(XLSX_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid .xlsx Excel workbook",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                # Guard against zip bombs (decompression ratio / total uncompressed size)
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > cfg.max_upload_size_bytes * 20:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Workbook expands beyond safe size limits",
                    )
                if "[Content_Types].xml" not in names:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid .xlsx archive structure",
                    )
        except zipfile.BadZipFile:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Corrupted .xlsx file",
            )
    elif ext == ".xls":
        if not content.startswith(XLS_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid legacy .xls workbook",
            )
    elif ext == ".csv":
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file appears to contain binary data",
            )

    return ext


async def read_validated_upload(
    file: UploadFile,
    settings: Optional[Settings] = None,
) -> tuple[str, str, bytes]:
    """Read an uploaded file safely with streaming cap enforcement."""
    cfg = settings or get_settings()
    filename = sanitize_filename(file.filename or "")
    chunks: list[bytes] = []
    total = 0
    chunk_size = 1024 * 1024  # 1 MB
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > cfg.max_upload_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {cfg.max_upload_size_mb} MB",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    ext = validate_uploaded_spreadsheet(filename, content, cfg)
    return filename, ext, content


def _is_blocked_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def fetch_logo_bytes(logo_url: Optional[str], settings: Optional[Settings] = None) -> Optional[bytes]:
    """Safely download and validate a remote company logo image with SSRF protections."""
    if not logo_url or not isinstance(logo_url, str):
        return None
    logo_url = logo_url.strip()
    parsed = urlparse(logo_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        logger.warning("Rejected logo URL with disallowed scheme")
        return None

    cfg = settings or get_settings()
    # Resolve hostname (prefer IPv4 to avoid WSL2/Docker IPv6 stalls) and reject non-public IPs
    try:
        addr_infos = socket.getaddrinfo(
            parsed.hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )
        for info in addr_infos:
            ip_str = info[4][0]
            if _is_blocked_ip(ip_str):
                logger.warning("Blocked logo fetch resolving to non-public IP")
                return None
    except socket.gaierror:
        logger.warning("Could not resolve logo URL hostname")
        return None

    try:
        with requests.get(logo_url, timeout=(3, 5), stream=True, allow_redirects=False) as resp:
            if resp.status_code != 200:
                return None
            content_type = resp.headers.get("Content-Type", "").lower()
            if not content_type.startswith("image/"):
                return None
            chunks = []
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > cfg.max_logo_size_bytes:
                    return None
                chunks.append(chunk)
            raw = b"".join(chunks)

        # Verify bytes represent a readable image
        with PILImage.open(io.BytesIO(raw)) as img:
            img.verify()
        return raw
    except Exception:
        logger.warning("Failed to fetch or validate company logo")
        return None


@contextmanager
def safe_temp_file(suffix: str = "") -> Iterator[str]:
    """Create a temporary file and guarantee cleanup on exit."""
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="slipstack_")
    os.close(fd)
    try:
        yield path
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
