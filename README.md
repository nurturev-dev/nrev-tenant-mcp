# nrev-tenant-mcp

A single-tool MCP server for switching the active nRev tenant for a user.

Companion to [`nrev-wf-mcp`](https://github.com/nurturev-dev/nrev-workflow-mcp). Both are sibling consumers of the same person-level JWT.

## Why a separate MCP

Tenant switching is a different concern from workflow building:

- **Different cadence**: `nrev-wf` ships friction fixes weekly; tenant switching changes once a year.
- **Different audience**: an operator switching tenants does not necessarily care about workflows. A 1-tool MCP is easier to reason about than one of 76 tools.
- **No shared state**: this MCP takes the JWT as a per-call parameter. No memory state, no race conditions with `nrev-wf`, no second auth step to manage.

## What it does

Wraps exactly one endpoint:

```
POST https://umws.public.prod.nurturev.com/user/switch_tenant
```

The nRev JWT is **person-level** — it does not change when tenants are switched. The umws server holds per-user "active tenant" state; `switch_tenant` flips that state. After a successful call, any other MCP / app using the same JWT (notably `nrev-wf-mcp`) will see the new tenant on the next API call. **No re-paste needed.**

## Install

In any Claude Code session:

```
/plugin marketplace add nurturev-dev/nrev-tenant-mcp
/plugin install nrev-tenant@nrev-tenant
```

Restart Claude Code. Run `/mcp` — you should see `nrev-tenant` connected with 1 tool.

### Prerequisites

Same as `nrev-wf`:

1. **Python 3.10 or later** — `python3 --version`
2. **`uv`** — `curl -LsSf https://astral.sh/uv/install.sh | sh`

## Usage

```
Use switch_tenant with:
  jwt=<paste your bearer token, with or without "Bearer " prefix>
  email=common.user@nurturev.com
  domain=otherdomain.com
  tenant_id=2          (optional — umws resolves by (email, domain))
```

### Successful response

```json
{
  "ok": true,
  "action": "switched",         // or "no_change" if already there
  "tenant_id": 2,
  "user_id": "331b7d34-...",
  "umws_response": { ... raw umws envelope ... },
  "note": "Subsequent nrev-wf-mcp calls using the same JWT will hit the new tenant — no re-paste needed."
}
```

### Error response (structured, never a traceback)

```json
{
  "ok": false,
  "error_kind": "umws_http_error",
  "status_code": 422,
  "body": {"error": "Email not provided in request"},
  "hint": "Pass `email` matching the JWT's email claim."
}
```

Error kinds:
| `error_kind` | Meaning |
|---|---|
| `missing_jwt` / `missing_email` / `missing_domain` | client-side validation, no API call made |
| `umws_http_error` | umws returned 4xx/5xx; `hint` is a one-liner for the common cases |
| `transport_error` | network failure (DNS, timeout); `message` has the cause |

## No `/plugin` slash command in your environment?

```bash
curl -sSL https://raw.githubusercontent.com/nurturev-dev/nrev-tenant-mcp/main/scripts/install.sh | bash
```

## Develop locally

```bash
git clone https://github.com/nurturev-dev/nrev-tenant-mcp
cd nrev-tenant-mcp
uv run pytest
```

Tests are pure mock-based — no JWT or network required.

To run the MCP server locally (e.g. to test from your own MCP client):

```bash
uv run nrev-tenant-mcp
```

## Release process

1. Bump `__version__` in `src/nrev_tenant_mcp/__init__.py`.
2. Run `bash scripts/sync-plugin.sh` to copy `src/` into `plugins/nrev-tenant/mcp/` and stamp the bundled `pyproject.toml`.
3. Update `.claude-plugin/marketplace.json` and `plugins/nrev-tenant/.claude-plugin/plugin.json` with the new version.
4. Update the release notes section below.
5. `git tag -a vX.Y.Z -m "..."` and push the tag — the installer reads the `/tags` API to find latest.

## Release notes

### v0.1.0 — initial release

Single tool: `switch_tenant(jwt, email, domain, tenant_id=None)` wrapping `POST https://umws.public.prod.nurturev.com/user/switch_tenant`. Returns structured `{ok, action, tenant_id, user_id, note}` on success; structured `{ok: false, error_kind, status_code, body, hint}` on failure (HTTP 422 email/domain, 401/403 JWT, 404 membership, 5xx transient).

JWT is per-call only. No in-memory state. `nrev-wf-mcp` and other JWT consumers automatically see the new tenant on their next API call.

Tests: 18 (input validation + success shapes + error mapping + HTTP wire shape).

## Repo

Public: https://github.com/nurturev-dev/nrev-tenant-mcp
