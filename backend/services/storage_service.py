import logging
from typing import Optional
from urllib.parse import quote

import requests

from core.config import Settings

logger = logging.getLogger("slipstack.storage")


class StorageError(RuntimeError):
    pass


class PrivateStorageService:
    """Pooled Supabase private storage service for payslip PDFs, combined PDFs, and ZIPs."""

    def __init__(self, settings: Settings, access_token: Optional[str] = None):
        self.settings = settings
        self.access_token = access_token
        self.bucket = settings.supabase_storage_bucket
        self.session = requests.Session()
        self.timeout = (5, self.settings.http_timeout_seconds)

    def _headers(self, content_type: Optional[str] = None, use_admin: bool = False) -> dict:
        extra = {}
        if content_type:
            extra["Content-Type"] = content_type
        if not use_admin and self.access_token:
            return self.settings.supabase_user_headers(self.access_token, extra)
        return self.settings.supabase_admin_headers(extra)

    def upload_bytes(self, storage_path: str, content: bytes, content_type: str = "application/pdf") -> str:
        """Upload object bytes to the private bucket using upsert so retries stay idempotent."""
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.settings.supabase_url}/storage/v1/object/{self.bucket}/{encoded_path}"
        headers = self._headers(content_type=content_type, use_admin=False)
        headers["x-upsert"] = "true"

        resp = self.session.post(url, headers=headers, data=content, timeout=self.timeout)
        if resp.status_code in (401, 403) and self.access_token and self.settings.supabase_service_key:
            admin_headers = self._headers(content_type=content_type, use_admin=True)
            admin_headers["x-upsert"] = "true"
            resp = self.session.post(url, headers=admin_headers, data=content, timeout=self.timeout)

        if resp.status_code not in (200, 201):
            raise StorageError(f"Storage upload failed ({resp.status_code}): {resp.text[:300]}")
        return storage_path

    def create_signed_url(self, storage_path: str, expires_in: Optional[int] = None) -> str:
        """Create a short-lived signed download URL for an object in the private bucket."""
        ttl = expires_in or self.settings.signed_url_ttl_seconds
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.settings.supabase_url}/storage/v1/object/sign/{self.bucket}/{encoded_path}"
        payload = {"expiresIn": ttl}

        resp = self.session.post(
            url,
            headers=self._headers(content_type="application/json", use_admin=False),
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403) and self.access_token and self.settings.supabase_service_key:
            resp = self.session.post(
                url,
                headers=self._headers(content_type="application/json", use_admin=True),
                json=payload,
                timeout=self.timeout,
            )

        if resp.status_code != 200:
            raise StorageError(f"Failed to generate signed URL ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        signed_rel = data.get("signedURL") or data.get("signedUrl")
        if not signed_rel:
            raise StorageError("Supabase did not return a signed URL")
        if signed_rel.startswith("http"):
            return signed_rel
        return f"{self.settings.supabase_url}/storage/v1{signed_rel}"

    def download_bytes(self, storage_path: str) -> bytes:
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.settings.supabase_url}/storage/v1/object/{self.bucket}/{encoded_path}"
        resp = self.session.get(
            url,
            headers=self._headers(use_admin=False),
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403) and self.access_token and self.settings.supabase_service_key:
            resp = self.session.get(
                url,
                headers=self._headers(use_admin=True),
                timeout=self.timeout,
            )
        if resp.status_code != 200:
            raise StorageError(f"Storage download failed ({resp.status_code})")
        return resp.content
