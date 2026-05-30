"""FastMCP server for nrev-tenant-mcp.

Exposes exactly ONE tool: `switch_tenant`. Nothing else.

Why a separate MCP at all (vs adding this to nrev-wf):
  - Different concern: tenant switching is server-side state on umws, not
    workflow building. Coupling release cadences is bad — nrev-wf ships
    a friction fix every week; tenant switching changes once a year.
  - Different audience: an operator switching tenants does not necessarily
    care about workflows. Keep the tool surface minimal for that flow.
  - Different lifecycle: nrev-wf holds a JWT in memory for the session.
    nrev-tenant takes the JWT inline per-call so there's no state and no
    second auth step to manage.

JWT handling:
  The MCP does NOT store the JWT. Every `switch_tenant` call accepts it as
  a parameter. This is intentional — no in-memory state means no expiry
  surprises, no race conditions with nrev-wf, no risk of stale tokens. The
  same JWT works across tenant switches because the JWT is person-level;
  the umws server holds per-user "active tenant" state.

Effect on nrev-wf:
  After a successful `switch_tenant`, subsequent calls from `nrev-wf`
  (using the same JWT) will hit the NEW tenant — no re-paste needed.
"""
from __future__ import annotations

from typing import Optional

from fastmcp import FastMCP

from nrev_tenant_mcp import __version__ as VERSION
from nrev_tenant_mcp.api import SwitchTenantError, switch_tenant as _switch_tenant_api

mcp = FastMCP("nrev-tenant")


@mcp.tool()
def switch_tenant(
    jwt: str,
    email: str,
    domain: str,
    tenant_id: Optional[int] = None,
) -> dict:
    """Switch the active tenant for a user on the nRev umws service.

    Wraps `POST https://umws.public.prod.nurturev.com/user/switch_tenant`.

    The nRev JWT is a person-level credential and DOES NOT CHANGE when the
    user moves between tenants. The umws server stores per-user "active
    tenant" state; this tool flips that state. After calling, any other
    MCP / app using the same JWT (notably nrev-wf-mcp) will see the new
    tenant on its next API call — no re-paste required.

    Required:
      - `jwt`: the user-level JWT (the same one you paste into nrev-wf).
        Pass either the bare token or "Bearer eyJ...". The MCP does not
        store this — it's sent through to umws on each call.
      - `email`: the user's email (must match the JWT's email claim).
      - `domain`: the target tenant's domain (e.g. "nurturev.com").

    Optional:
      - `tenant_id`: integer tenant id. The umws endpoint resolves
        primarily by (email, domain) so this is a hint only. Pass it if
        you have it; omit otherwise.

    Returns the umws response dict on success. Typical shapes:
      {"message": "User already mapped to tenant with domain X",
       "user_id": "...", "tenant_id": 1, "action": "no_change"}
      ↑ idempotent — you're already in that tenant.

      {"message": "...", "user_id": "...", "tenant_id": 2,
       "action": "switched" or similar}
      ↑ active tenant actually changed.

    On error returns a structured `{ok: false, error_kind, status_code,
    body}` dict instead of raising — so the agent can react without
    parsing a traceback. Common errors:
      - HTTP 422 "Email not provided" → you passed an empty/missing email
      - HTTP 422 "Domain not provided" → you passed an empty/missing domain
      - HTTP 401/403 → JWT invalid, expired, or doesn't match the email
      - HTTP 404 → user/domain combination not registered in umws

    Security: the JWT is sent to umws.public.prod.nurturev.com over HTTPS
    on each call. It is never persisted, logged, or retained in this MCP's
    memory after the call returns.
    """
    if not jwt or not isinstance(jwt, str):
        return {
            "ok": False,
            "error_kind": "missing_jwt",
            "message": "jwt is required (pass the bare token or 'Bearer eyJ...').",
        }
    # Strip optional "Bearer " prefix so callers can paste either shape.
    if jwt.lower().startswith("bearer "):
        jwt = jwt[7:].strip()

    if not email or not isinstance(email, str):
        return {
            "ok": False,
            "error_kind": "missing_email",
            "message": "email is required (must match the JWT's email claim).",
        }
    if not domain or not isinstance(domain, str):
        return {
            "ok": False,
            "error_kind": "missing_domain",
            "message": "domain is required (e.g. 'nurturev.com').",
        }

    try:
        resp = _switch_tenant_api(
            jwt=jwt,
            email=email,
            domain=domain,
            tenant_id=tenant_id,
        )
    except SwitchTenantError as e:
        return {
            "ok": False,
            "error_kind": "umws_http_error",
            "status_code": e.status_code,
            "body": e.body,
            "hint": _hint_for_umws_error(e.status_code, e.body),
        }
    except Exception as e:  # network / timeout / etc.
        return {
            "ok": False,
            "error_kind": "transport_error",
            "message": str(e),
        }

    return {
        "ok": True,
        "umws_response": resp,
        # Pull `action` to the top so agents don't have to dig.
        "action": resp.get("action"),
        "tenant_id": resp.get("tenant_id"),
        "user_id": resp.get("user_id"),
        "note": (
            "Subsequent nrev-wf-mcp calls using the same JWT will hit the "
            "new tenant — no re-paste needed."
        ),
    }


def _hint_for_umws_error(status_code: int, body) -> str:
    """Turn known umws error shapes into actionable hints."""
    body_str = ""
    if isinstance(body, dict):
        body_str = str(body.get("error") or body.get("detail") or body).lower()
    elif isinstance(body, str):
        body_str = body.lower()

    if status_code == 422:
        if "email" in body_str:
            return "Pass `email` matching the JWT's email claim."
        if "domain" in body_str:
            return "Pass `domain` (e.g. 'nurturev.com')."
        return "Check email + domain fields are present and non-empty."
    if status_code in (401, 403):
        return (
            "JWT rejected. Grab a fresh one from app.nrev.ai → DevTools → "
            "Network → Authorization header."
        )
    if status_code == 404:
        return (
            "User/domain not registered in umws. Verify the email is "
            "actually a member of the target domain's tenant."
        )
    if status_code >= 500:
        return (
            "umws server error. Retry once; if it persists, ping the "
            "platform team."
        )
    return f"Unhandled umws status {status_code}."


def main() -> None:
    """Entrypoint for `nrev-tenant-mcp` script (pyproject [project.scripts])."""
    mcp.run()


if __name__ == "__main__":
    main()
