import os
from functools import lru_cache
from typing import List

from dotenv import load_dotenv

load_dotenv()


def _parse_csv_env(name: str, default: str) -> List[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings:
    """Application configuration loaded from environment variables."""

    def __init__(self) -> None:
        self.app_name: str = os.environ.get("APP_NAME", "SlipStack API")
        self.app_version: str = os.environ.get("APP_VERSION", "3.0.0")
        self.environment: str = os.environ.get("ENVIRONMENT", "development")

        self.supabase_url: str = os.environ.get("SUPABASE_URL", "").rstrip("/")
        # Prefer explicit service role key if configured, else SUPABASE_KEY.
        self.supabase_service_key: str = (
            os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
            or os.environ.get("SUPABASE_KEY")
            or ""
        )
        self.supabase_anon_key: str = os.environ.get("SUPABASE_ANON_KEY", "")
        self.supabase_jwt_secret: str = os.environ.get("SUPABASE_JWT_SECRET", "")
        self.supabase_storage_bucket: str = os.environ.get(
            "SUPABASE_SLIPS_BUCKET", "salary-slips"
        )
        self.supabase_logo_bucket: str = os.environ.get(
            "SUPABASE_LOGO_BUCKET", "company-logos"
        )

        self.cors_origins: List[str] = _parse_csv_env(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        )
        self.max_upload_size_mb: int = int(os.environ.get("MAX_UPLOAD_SIZE_MB", "15"))
        self.max_upload_size_bytes: int = self.max_upload_size_mb * 1024 * 1024
        self.max_logo_size_bytes: int = int(os.environ.get("MAX_LOGO_SIZE_MB", "5")) * 1024 * 1024
        self.signed_url_ttl_seconds: int = int(
            os.environ.get("SIGNED_URL_TTL_SECONDS", "900")
        )
        self.slip_retention_days: int = int(
            os.environ.get("SLIP_RETENTION_DAYS", "3650")
        )
        self.http_timeout_seconds: int = int(
            os.environ.get("HTTP_TIMEOUT_SECONDS", "15")
        )

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)

    @staticmethod
    def is_jwt_key(key: str) -> bool:
        """Legacy Supabase keys are JWTs (3 dot-separated parts); sb_secret_* / sb_publishable_* are not."""
        return bool(key) and key.count(".") == 2 and not key.startswith("sb_")

    def supabase_admin_headers(self, extra: dict | None = None) -> dict:
        """Headers for server-side Supabase REST/Storage calls without mis-sending non-JWT keys as Bearer."""
        headers = {
            "apikey": self.supabase_service_key,
            "Content-Type": "application/json",
        }
        if self.is_jwt_key(self.supabase_service_key):
            headers["Authorization"] = f"Bearer {self.supabase_service_key}"
        if extra:
            headers.update(extra)
        return headers

    def supabase_user_headers(self, user_access_token: str, extra: dict | None = None) -> dict:
        """Headers forwarding the authenticated user's JWT so Supabase RLS applies directly."""
        apikey = self.supabase_anon_key or self.supabase_service_key
        headers = {
            "apikey": apikey,
            "Authorization": f"Bearer {user_access_token}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
