"""Tests for nrev-tenant-mcp's single tool: switch_tenant.

Coverage:
- happy paths (action: "no_change" + "switched")
- input validation (missing jwt / email / domain)
- "Bearer " prefix stripping
- structured error responses for umws 422 / 401 / 500
- transport failures (timeouts, DNS, etc.) surfaced cleanly
- tenant_id forwarding
"""
from __future__ import annotations

from unittest.mock import patch

from nrev_tenant_mcp.api import SwitchTenantError, switch_tenant as switch_tenant_api
from nrev_tenant_mcp.server import switch_tenant as switch_tenant_tool


# ════════════════════════════════════════════════════════════════════════
# Tool: input validation
# ════════════════════════════════════════════════════════════════════════


def test_tool_rejects_missing_jwt():
    resp = switch_tenant_tool(jwt="", email="a@b.com", domain="b.com")
    assert resp["ok"] is False
    assert resp["error_kind"] == "missing_jwt"


def test_tool_rejects_missing_email():
    resp = switch_tenant_tool(jwt="eyJ...", email="", domain="b.com")
    assert resp["ok"] is False
    assert resp["error_kind"] == "missing_email"


def test_tool_rejects_missing_domain():
    resp = switch_tenant_tool(jwt="eyJ...", email="a@b.com", domain="")
    assert resp["ok"] is False
    assert resp["error_kind"] == "missing_domain"


def test_tool_strips_bearer_prefix():
    """User pastes the Authorization header verbatim — accept it."""
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {"action": "no_change", "tenant_id": 1}
        switch_tenant_tool(
            jwt="Bearer eyJabc...", email="a@b.com", domain="b.com",
        )
    # The API got the bare token (no "Bearer ")
    called_jwt = m.call_args.kwargs["jwt"]
    assert called_jwt == "eyJabc..."


def test_tool_accepts_bare_token_unchanged():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {"action": "no_change", "tenant_id": 1}
        switch_tenant_tool(jwt="eyJxyz", email="a@b.com", domain="b.com")
    assert m.call_args.kwargs["jwt"] == "eyJxyz"


def test_tool_forwards_tenant_id_when_passed():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {"action": "switched", "tenant_id": 42}
        switch_tenant_tool(
            jwt="eyJ", email="a@b.com", domain="b.com", tenant_id=42,
        )
    assert m.call_args.kwargs["tenant_id"] == 42


def test_tool_omits_tenant_id_when_none():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {"action": "no_change", "tenant_id": 1}
        switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert m.call_args.kwargs["tenant_id"] is None


# ════════════════════════════════════════════════════════════════════════
# Tool: success shapes
# ════════════════════════════════════════════════════════════════════════


def test_tool_returns_action_at_top_level_no_change():
    """The no-op (already in tenant) case — verified live 2026-05-30."""
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {
            "message": "User already mapped to tenant with domain nurturev.com",
            "user_id": "331b7d34-9173-40fe-84f7-545a9d3a15a8",
            "tenant_id": 1,
            "action": "no_change",
        }
        resp = switch_tenant_tool(
            jwt="eyJ", email="sayanta@nurturev.com", domain="nurturev.com",
        )
    assert resp["ok"] is True
    assert resp["action"] == "no_change"
    assert resp["tenant_id"] == 1
    assert resp["user_id"] == "331b7d34-9173-40fe-84f7-545a9d3a15a8"
    # The raw umws response is still available for callers that want it
    assert resp["umws_response"]["message"].startswith("User already mapped")


def test_tool_handles_real_switch_action():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {
            "message": "Switched tenant",
            "user_id": "u-1",
            "tenant_id": 2,
            "action": "switched",
        }
        resp = switch_tenant_tool(
            jwt="eyJ", email="a@nurturev.com", domain="other.com", tenant_id=2,
        )
    assert resp["ok"] is True
    assert resp["action"] == "switched"
    assert resp["tenant_id"] == 2


def test_tool_includes_note_about_nrev_wf():
    """Make sure the agent sees the hint about the JWT carrying over."""
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.return_value = {"action": "no_change", "tenant_id": 1}
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert "nrev-wf" in resp["note"].lower()


# ════════════════════════════════════════════════════════════════════════
# Tool: error mapping
# ════════════════════════════════════════════════════════════════════════


def test_tool_maps_422_email_missing_to_hint():
    """umws live error shape: {"error": "Email not provided in request"}."""
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(
            status_code=422,
            body={"error": "Email not provided in request"},
        )
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert resp["ok"] is False
    assert resp["error_kind"] == "umws_http_error"
    assert resp["status_code"] == 422
    assert "email" in resp["hint"].lower()


def test_tool_maps_422_domain_missing_to_hint():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(
            status_code=422,
            body={"error": "Domain not provided in request"},
        )
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert resp["status_code"] == 422
    assert "domain" in resp["hint"].lower()


def test_tool_maps_401_to_jwt_hint():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(status_code=401, body={"detail": "unauthorized"})
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert "jwt" in resp["hint"].lower()
    assert "app.nrev.ai" in resp["hint"].lower()


def test_tool_maps_403_to_jwt_hint():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(status_code=403, body={"detail": "forbidden"})
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert "jwt" in resp["hint"].lower()


def test_tool_maps_404_to_tenant_membership_hint():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(status_code=404, body={"detail": "not found"})
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert "member" in resp["hint"].lower() or "register" in resp["hint"].lower()


def test_tool_maps_500_to_retry_hint():
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = SwitchTenantError(status_code=500, body="Internal Server Error")
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert "retry" in resp["hint"].lower() or "platform" in resp["hint"].lower()


def test_tool_surfaces_transport_error_cleanly():
    """Timeouts, DNS failures, etc. should not surface as tracebacks."""
    with patch("nrev_tenant_mcp.server._switch_tenant_api") as m:
        m.side_effect = ConnectionError("dns lookup failed")
        resp = switch_tenant_tool(jwt="eyJ", email="a@b.com", domain="b.com")
    assert resp["ok"] is False
    assert resp["error_kind"] == "transport_error"
    assert "dns lookup failed" in resp["message"]


# ════════════════════════════════════════════════════════════════════════
# API client: shape of the underlying call
# ════════════════════════════════════════════════════════════════════════


def test_api_posts_to_umws_with_bearer_and_body():
    """The HTTP layer: confirm method, URL, headers, JSON body."""
    captured = {}

    class _FakeResp:
        status_code = 200
        def json(self): return {"action": "no_change", "tenant_id": 1}

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeResp()

    with patch("nrev_tenant_mcp.api.httpx.Client", _FakeClient):
        resp = switch_tenant_api(
            jwt="eyJabc",
            email="a@b.com",
            domain="b.com",
            tenant_id=7,
        )

    assert resp == {"action": "no_change", "tenant_id": 1}
    assert captured["url"].endswith("/user/switch_tenant")
    assert captured["url"].startswith("https://umws.public.prod.nurturev.com")
    assert captured["headers"]["Authorization"] == "Bearer eyJabc"
    assert captured["headers"]["Content-Type"] == "application/json"
    assert captured["json"] == {"email": "a@b.com", "domain": "b.com", "tenant_id": 7}


def test_api_omits_tenant_id_from_body_when_none():
    captured = {}

    class _FakeResp:
        status_code = 200
        def json(self): return {"action": "no_change", "tenant_id": 1}

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers, json):
            captured["json"] = json
            return _FakeResp()

    with patch("nrev_tenant_mcp.api.httpx.Client", _FakeClient):
        switch_tenant_api(jwt="eyJ", email="a@b.com", domain="b.com")

    assert "tenant_id" not in captured["json"]
    assert captured["json"] == {"email": "a@b.com", "domain": "b.com"}


def test_api_raises_switch_tenant_error_on_4xx():
    class _FakeResp:
        status_code = 422
        def json(self): return {"error": "Email not provided in request"}

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, *a, **kw): return _FakeResp()

    import pytest
    with patch("nrev_tenant_mcp.api.httpx.Client", _FakeClient):
        with pytest.raises(SwitchTenantError) as exc_info:
            switch_tenant_api(jwt="eyJ", email="a@b.com", domain="b.com")
    assert exc_info.value.status_code == 422
    assert exc_info.value.body == {"error": "Email not provided in request"}


def test_api_raises_with_text_body_when_response_not_json():
    """umws sometimes returns plain "Internal Server Error" text on 500."""
    class _FakeResp:
        status_code = 500
        text = "Internal Server Error"
        def json(self): raise ValueError("not json")

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, *a, **kw): return _FakeResp()

    import pytest
    with patch("nrev_tenant_mcp.api.httpx.Client", _FakeClient):
        with pytest.raises(SwitchTenantError) as exc_info:
            switch_tenant_api(jwt="eyJ", email="a@b.com", domain="b.com")
    assert exc_info.value.status_code == 500
    assert exc_info.value.body == "Internal Server Error"


# ════════════════════════════════════════════════════════════════════════
# Version
# ════════════════════════════════════════════════════════════════════════


def test_package_exposes_version_string():
    import nrev_tenant_mcp
    assert isinstance(nrev_tenant_mcp.__version__, str)
    parts = nrev_tenant_mcp.__version__.split(".")
    assert len(parts) == 3, "expected semver MAJOR.MINOR.PATCH"
