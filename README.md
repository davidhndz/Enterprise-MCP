# Enterprise MCP — Local Setup & Entra Identity Test

This repository is an early proof of concept for a **secure enterprise Model Context Protocol (MCP) server**. The current focus is Microsoft Entra ID authentication: signing in as a real employee, obtaining a delegated access token for the MCP API, and validating identity. Jira/GitHub search tools and Microsoft Foundry integration are **not part of this setup yet**.

This README covers installing the existing project and running **`scripts/test_entra_identity.py`**. That script tests interactive Entra sign-in and token acquisition; it does **not** call the running MCP server, verify its access token on the server, or test document permissions.

## Prerequisites

- **Python 3.14** (specified by `.python-version` and `pyproject.toml`).
- **uv** Python package/project manager.
- Access to your organization's **Microsoft Entra ID tenant**.
- Two Entra app registrations configured as described below (or their existing client IDs).
- A browser for interactive Microsoft sign-in.

## Dependencies

Install from the project's `pyproject.toml` and `uv.lock` using `uv sync`.

| Package | Purpose |
| --- | --- |
| `mcp[cli]` | MCP server framework and development tooling. |
| `msal` | Interactive Microsoft Entra authentication in the test script. |
| `pyjwt[crypto]` | JWT signature and claims verification used by the server-side verifier. |
| `uvicorn` | ASGI server for hosting the MCP application. |
| `httpx2` | Development dependency in the current project configuration. |
| `python-dotenv` | Loads the local `.env` file; imported by `test_entra_identity.py` and authentication configuration. |

**Note:** `python-dotenv` is imported in the source code but is not declared as a direct dependency in the uploaded `pyproject.toml`. If `uv sync` does not make it available, add it explicitly with `uv add python-dotenv`.

## 1. Install

From the repository root (`enterprise-mcp/`):

```powershell
uv python install 3.14
uv sync
```

If `uv` is not installed, install it first following the official uv installation instructions. Commands below are run from the **repository root**, not from `scripts/`.

## 2. Entra app registration requirements

The identity test expects **two distinct client IDs**:

1. **MCP API app registration** (`MCP_API_CLIENT_ID`): represents the protected MCP API. Under **Expose an API**, its Application ID URI must be `api://<MCP_API_CLIENT_ID>` and it must expose a **delegated scope** named `mcp.access`.
2. **Local client app registration** (`MCP_LOCAL_CLIENT_ID`): represents the script performing interactive sign-in. Configure it as a **public client** with a desktop/mobile redirect URI appropriate for MSAL interactive login (commonly `http://localhost`). Under **API permissions**, grant it the MCP API's delegated `mcp.access` permission; complete user/admin consent as required by tenant policy.

Both registrations must be usable in the specified tenant. The script requests the exact scope `api://<MCP_API_CLIENT_ID>/mcp.access`.

## 3. Configure `.env`

Create or edit `.env` in the **repository root**:

```dotenv
# Entra configuration required by test_entra_identity.py
ENTRA_TENANT_ID=<your-tenant-guid>
MCP_API_CLIENT_ID=<mcp-api-app-client-id>
MCP_LOCAL_CLIENT_ID=<local-public-client-app-client-id>

# Server configuration (only needed when running the MCP server)
AUTH_MODE=entra
ENTRA_AUDIENCE=api://<mcp-api-app-client-id>
MCP_RESOURCE_URL=http://127.0.0.1:8000/mcp
MCP_REQUIRED_SCOPE=mcp.access
```

The **three `ENTRA_TENANT_ID`, `MCP_API_CLIENT_ID`, and `MCP_LOCAL_CLIENT_ID` values** are all that `test_entra_identity.py` reads. `ENTRA_AUDIENCE`, `AUTH_MODE`, and the MCP settings are used by the server's authentication configuration, **not by this test**.

Keep `.env` private; the repository's `.gitignore` already excludes it. Do not commit access tokens, secrets, or private keys.

## 4. Run the identity test

From the repository root:

```powershell
uv run python scripts/test_entra_identity.py
```

A browser-based Microsoft sign-in flow should open. Sign in with an account from your configured Entra tenant and complete any required consent or multifactor authentication prompts.

On success, expect output similar to:

```text
Opening Microsoft Entra sign-in...

========================================
Bobrick Enterprise MCP - V1B
========================================

Entra authentication: PASS

Name:       Example Employee
Username:   employee@example.com
Object ID:  <user-object-id>
Tenant ID:  <tenant-id>

Scope:      api://<api-client-id>/mcp.access
Access token acquired: YES

V1B: PASS
```

The script displays identity claims from MSAL's **ID token** (`name`, `preferred_username`, `oid`, `tid`), plus the granted scope, and confirms an **access token** was acquired. It intentionally does **not** print the access token.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Missing required environment variable` | `.env` is in the repository root, variable names match exactly, and you are running the command from that root. |
| `ModuleNotFoundError: dotenv` | Run `uv add python-dotenv`, then rerun the script. |
| `invalid_scope` or resource/scope not found | MCP API registration exposes `mcp.access` under `api://<MCP_API_CLIENT_ID>` and the ID is correct. |
| `unauthorized_client` / redirect URI problem | The local client is configured as a public client and its redirect URI supports interactive sign-in. |
| Consent or permission error | The local client has the delegated MCP API permission and the required tenant consent has been granted. |
| Sign-in succeeds but script reports failure | Read the `Error`, `Description`, and `Correlation ID` printed by the script to identify the Entra error. |

## What this test proves—and what it does not

**Passing means:** an interactive user can authenticate with Entra ID, MSAL returns ID token claims, and the local client acquires an access token for the configured MCP API scope.

**Not yet proven by this script:** access-token signature/audience validation by `EntraTokenVerifier`, authenticated requests reaching the MCP server, user identity propagation through Microsoft Foundry, downstream Microsoft Graph access, or per-user Jira/GitHub permission trimming. Those require separate tests.

## Relevant files

```text
enterprise-mcp/
├── .python-version
├── pyproject.toml
├── uv.lock
├── .env                          # local configuration; not committed
├── scripts/
│   ├── test_entra_identity.py   # run this test
│   └── test_entra_token_verifier.py
└── src/enterprise_mcp/
    ├── server.py
    └── auth/
        ├── config.py
        ├── factory.py
        └── entra_token_verifier.py
```

**Next step after this test:** independently verify that the MCP server accepts correctly issued Entra access tokens and rejects invalid ones, then test that the authenticated employee identity is preserved for downstream permission-aware retrieval.
