# nrev-tenant — Claude Code plugin

One tool. `switch_tenant`. Internal NurtureV tool — auth is per-call user-level JWT (never stored).

Current version: **v0.1.0** — see release notes in the [repo README](https://github.com/nurturev-dev/nrev-tenant-mcp#release-notes).

## What it does

Wraps `POST https://umws.public.prod.nurturev.com/user/switch_tenant`. After a successful call the user's active tenant is updated server-side; any other MCP / app using the same JWT (notably `nrev-wf-mcp`) will see the new tenant on the next API call — no re-paste needed.

The JWT is **person-level** and does not change across tenants.

## Install

In any Claude Code session:

```
/plugin marketplace add nurturev-dev/nrev-tenant-mcp
/plugin install nrev-tenant@nrev-tenant
```

Restart Claude Code. Run `/mcp` — you should see `nrev-tenant` connected with 1 tool.

### Prerequisites (one-time)

Same as `nrev-wf`:

1. **Python 3.10 or later** — `python3 --version`
2. **`uv`** — `curl -LsSf https://astral.sh/uv/install.sh | sh`

## Usage

```
Use switch_tenant with jwt=<paste>, email=common.user@nurturev.com, domain=otherdomain.com
```

The tool returns `{ok, action, tenant_id, user_id, note}` on success. `action` will be `"no_change"` if you were already in that tenant, otherwise the umws-side action label.

On error you get `{ok: false, error_kind, status_code, body, hint}` — `hint` translates the common 422/401/404 cases into a single line you can act on.

## No `/plugin` slash command in your environment?

Use the one-line installer:

```bash
curl -sSL https://raw.githubusercontent.com/nurturev-dev/nrev-tenant-mcp/main/scripts/install.sh | bash
```

## Source

Repo (public): https://github.com/nurturev-dev/nrev-tenant-mcp
