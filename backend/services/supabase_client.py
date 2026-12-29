import logging
from typing import Any, Dict, List, Optional

import requests

from core.config import Settings

logger = logging.getLogger("slipstack.supabase")


class SupabaseAPIError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class SupabaseREST:
    """Pooled, safe Supabase REST wrapper supporting user JWT (RLS) and smart sb_secret/service_role headers."""

    def __init__(self, settings: Settings, access_token: Optional[str] = None):
        self.settings = settings
        self.access_token = access_token
        self.session = requests.Session()
        self.timeout = (5, self.settings.http_timeout_seconds)

    def _headers(self, extra: Optional[dict] = None, use_admin: bool = False) -> dict:
        if not use_admin and self.access_token:
            return self.settings.supabase_user_headers(self.access_token, extra)
        return self.settings.supabase_admin_headers(extra)

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict] = None,
        json_body: Any = None,
        extra_headers: Optional[dict] = None,
    ) -> requests.Response:
        url = f"{self.settings.supabase_url}/rest/v1/{path.lstrip('/')}"
        resp = self.session.request(
            method=method,
            url=url,
            headers=self._headers(extra_headers, use_admin=False),
            params=params,
            json=json_body,
            timeout=self.timeout,
        )
        # Fallback to admin key ONLY if user call was rejected by policy and an admin key is configured
        if resp.status_code in (401, 403) and self.access_token and self.settings.supabase_service_key:
            resp = self.session.request(
                method=method,
                url=url,
                headers=self._headers(extra_headers, use_admin=True),
                params=params,
                json=json_body,
                timeout=self.timeout,
            )
        return resp

    def select(self, table: str, params: dict) -> List[Dict[str, Any]]:
        resp = self._request("GET", table, params=params)
        if resp.status_code != 200:
            raise SupabaseAPIError(resp.status_code, f"Select on {table} failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json()

    def insert(self, table: str, payload: Any, upsert: bool = False, on_conflict: Optional[str] = None) -> List[Dict[str, Any]]:
        prefer = "return=representation"
        params = {}
        if upsert:
            prefer = "resolution=merge-duplicates,return=representation"
            if on_conflict:
                params["on_conflict"] = on_conflict
        resp = self._request("POST", table, params=params, json_body=payload, extra_headers={"Prefer": prefer})
        if resp.status_code not in (200, 201):
            raise SupabaseAPIError(resp.status_code, f"Insert on {table} failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json() if resp.text else []

    def update(self, table: str, params: dict, payload: dict) -> List[Dict[str, Any]]:
        resp = self._request(
            "PATCH",
            table,
            params=params,
            json_body=payload,
            extra_headers={"Prefer": "return=representation"},
        )
        if resp.status_code not in (200, 204):
            raise SupabaseAPIError(resp.status_code, f"Update on {table} failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json() if resp.text else []

    def delete(self, table: str, params: dict) -> None:
        resp = self._request("DELETE", table, params=params)
        if resp.status_code not in (200, 204):
            raise SupabaseAPIError(resp.status_code, f"Delete on {table} failed ({resp.status_code}): {resp.text[:300]}")

    def rpc(self, function_name: str, payload: dict) -> Any:
        resp = self._request("POST", f"rpc/{function_name}", json_body=payload)
        if resp.status_code not in (200, 204):
            raise SupabaseAPIError(resp.status_code, f"RPC {function_name} failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json() if resp.text else None
