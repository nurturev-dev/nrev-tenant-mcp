"""Thin httpx wrapper for the umws /user/switch_tenant endpoint.

We don't need a fancy client here — the entire MCP is one POST. Keeping
this in its own module just makes it easy to mock in tests.
"""
from __future__ import annotations

from typing import Any, Optional

import httpx

UMWS_BASE = "https://umws.public.prod.nurturev.com"
SWITCH_TENANT_PATH = "/user/switch_tenant"

# Tight timeout — switch_tenant is a small server-side state update, not a
# long-running job. If it's slow, something's wrong, surface that.
DEFAULT_TIMEOUT_SECONDS = 15.0


class SwitchTenantError(RuntimeError):
    """Raised when umws returns a non-2xx response.

    Captures the HTTP status and the parsed/raw response body so the MCP
    tool can return them as structured error data (instead of leaking a
    traceback to the agent).
    """

    def __init__(self, status_code: int, body: Any, message: Optional[str] = None) -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(message or f"umws returned HTTP {status_code}: {body!r}")


def switch_tenant(
    *,
    jwt: str,
    email: str,
    domain: str,
    tenant_id: Optional[int] = None,
    base_url: str = UMWS_BASE,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict:
    """POST /user/switch_tenant on umws.

    The umws endpoint requires `email` AND `domain` in the body. `tenant_id`
    is accepted but the API resolves to the (email, domain) pair regardless,
    so we treat tenant_id as a no-op hint useful only for logs.

    Returns the parsed JSON response on 2xx. Raises SwitchTenantError on
    any non-2xx — caller can inspect `.status_code` and `.body`.

    Verified live 2026-05-30 against prod (response shape):
      - already in tenant: {"message": "User already mapped to tenant ...",
                            "user_id": "...", "tenant_id": 1, "action": "no_change"}
      - actual switch:    similar envelope with action != "no_change"
      - missing field:    HTTP 422 + {"error": "Email not provided in request"}
                          / {"error": "Domain not provided in request"}
    """
    url = f"{base_url}{SWITCH_TENANT_PATH}"
    body: dict = {"email": email, "domain": domain}
    if tenant_id is not None:
        body["tenant_id"] = tenant_id

    headers = {
        "Authorization": f"Bearer {jwt}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=body)

    # Try JSON, fall back to text
    try:
        parsed = resp.json()
    except Exception:
        parsed = resp.text

    if resp.status_code >= 400:
        raise SwitchTenantError(status_code=resp.status_code, body=parsed)

    if not isinstance(parsed, dict):
        # Server sent unexpected non-object response on success — preserve
        # it under a known key so the caller still gets *something*.
        return {"raw": parsed}
    return parsed
