# Enterprise MCP — Local Setup & Entra Identity Test

This repository is an early proof of concept for a **secure enterprise Model Context Protocol (MCP) server**. The current focus is Microsoft Entra ID authentication: signing in as a real employee, obtaining a delegated access token for the MCP API, and validating identity. The authenticated `whoami` tool returns identity from the server-validated access token. Jira/GitHub search tools and Microsoft Foundry integration are **not part of this setup yet**.

Microsoft Entra is the server's only authentication provider. The temporary local
token issuer, development keys, and development authentication mode have been
removed. Entra access tokens are JWTs; `pyjwt[crypto]` remains necessary to verify
Microsoft's signatures and token claims. Offline security tests use isolated test
keys only; they do not enable another authentication mode in the server.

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

`python-dotenv` is declared as a direct dependency in `pyproject.toml`.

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
ENTRA_AUDIENCE=<mcp-api-app-client-id>
MCP_RESOURCE_URL=http://127.0.0.1:8000/mcp
MCP_REQUIRED_SCOPE=mcp.access
```

The **three `ENTRA_TENANT_ID`, `MCP_API_CLIENT_ID`, and `MCP_LOCAL_CLIENT_ID` values** are all that `test_entra_identity.py` reads. `ENTRA_AUDIENCE` and the MCP settings are used by the server's authentication configuration, **not by this test**.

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

The script displays identity claims from MSAL's **ID token** (`name`, `preferred_username`, `oid`, `tid`), plus the granted scope, and confirms an **access token** was acquired. It intentionally does **not** print the access token. On Windows, sign-in is saved in an encrypted cache for subsequent runs; see the persistent desktop sign-in instructions below.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Missing required environment variable` | `.env` is in the repository root, variable names match exactly, and you are running the command from that root. |
| `ModuleNotFoundError: dotenv` | Run `uv sync`, then rerun the script with `uv run`. |
| `invalid_scope` or resource/scope not found | MCP API registration exposes `mcp.access` under `api://<MCP_API_CLIENT_ID>` and the ID is correct. |
| `unauthorized_client` / redirect URI problem | The local client is configured as a public client and its redirect URI supports interactive sign-in. |
| Consent or permission error | The local client has the delegated MCP API permission and the required tenant consent has been granted. |
| Sign-in fails | Check the Microsoft browser error and tenant consent requirements. The client avoids printing raw authentication responses. |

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
│   ├── test_entra_mcp.py          # real Entra -> MCP -> whoami
│   ├── test_entra_token_verifier.py
│   └── test_entra_mcp_offline.py  # isolated Entra security tests
└── src/enterprise_mcp/
    ├── server.py
    └── auth/
        ├── config.py
        ├── factory.py
        └── entra_token_verifier.py
```

## 5. Test Entra authentication against the MCP server

Run these commands in PowerShell from the repository root. The server accepts
**Entra v2 access tokens**. In the MCP API app registration's manifest, confirm
`api.requestedAccessTokenVersion` is `2` if the client obtains v1 tokens.
Change this on **Bobrick Enterprise MCP API - Dev**, not the Local Client.
In its manifest, find the existing `api` object and change only the
`requestedAccessTokenVersion` value to `2`, preserving its scopes and other fields.
Save, then rerun the client for a fresh token. The client reports the version and
audience as unverified diagnostic hints; only server-side verification establishes
identity. See [Microsoft's MCP setup instructions](https://learn.microsoft.com/en-us/entra/agent-id/secure-mcp-server-with-entra-id#step-2-set-the-access-token-version-to-v2).
The scope URI remains `api://<MCP_API_CLIENT_ID>/mcp.access`, but a v2 access
token's `aud` is the API's client ID GUID, **without** the `api://` prefix.
See [Microsoft's access-token claims reference](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference).

### Run the offline authorization tests first

```powershell
uv run python scripts/test_entra_token_verifier.py
uv run python scripts/test_entra_mcp_offline.py
```

The integration test uses the real Entra verifier, HTTP middleware, MCP client,
and `whoami` tool. It replaces only Microsoft's signing-key discovery with an
in-memory RSA test key; it does not contact Microsoft or change `.env`.
It checks missing/malformed tokens, invalid signatures, wrong audience/issuer/
tenant/version, expiry, and missing delegated scopes (401), a correctly signed
token with `other.scope` instead of `mcp.access` (403), and successful `whoami`
calls by two distinct employees. These are synthetic test tokens, not live Entra
tokens. No test key or bypass is installed in the running server.

### Terminal 1: start the real server

The following process-level overrides take precedence over `.env`; they do not
rewrite it. The tenant and app IDs remain in your existing `.env`.

```powershell
$env:ENTRA_AUDIENCE = '4f0eb296-9b95-49fc-a8f8-4139320f5983'
$env:MCP_RESOURCE_URL = 'http://127.0.0.1:8000/mcp'
$env:MCP_REQUIRED_SCOPE = 'mcp.access'
uv run uvicorn enterprise_mcp.server:app --host 127.0.0.1 --port 8000
```

The GUID above is the current Bobrick development MCP API client ID. Replace it
if using another API registration. Keep this terminal open; Ctrl+C stops the
server. If port 8000 is occupied, stop your existing test server first or choose
another port and update both the resource URL and client `--url`.

### Terminal 2: sign in and call `whoami`

```powershell
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp
```

Complete browser sign-in with your Bobrick account. The script checks that
missing and malformed tokens receive 401, signs in, changes the acquired token's
signature and expects 401, then uses the original access token to discover and
call `whoami`. It checks the returned employee and tenant IDs against the
sign-in result and requires `mcp.access` in the server-established identity.
Access tokens are never printed. The desktop client stores its MSAL token cache
encrypted with Windows DPAPI, including refresh tokens used for silent renewal.

### Persistent desktop sign-in (Windows)

Both `test_entra_identity.py` and `test_entra_mcp.py` now try the encrypted cache
first. The first run opens Microsoft sign-in. Later runs reuse an unexpired token
or ask MSAL to silently renew it; browser sign-in is used when necessary. Entra
policy, MFA requirements, expiration, or revocation can require sign-in again.
Server restarts do not clear this client-side cache.

The cache is stored under
`%LOCALAPPDATA%\Bobrick\EnterpriseMCP\<tenant>\<local-client>\<api>\tokens.bin`,
outside this repository and OneDrive. It is protected for the Windows user by
DPAPI, with MSAL Extensions file locking. There is no plaintext fallback and
other platforms currently fail with an explicit error. Do not redirect
`LOCALAPPDATA` to a shared or synced folder. Encryption does not protect against
malware running as the same Windows user.

```powershell
# Choose a specific account; required if multiple accounts are cached.
uv run python scripts/test_entra_mcp.py --account your.name@bobrick.com

# Open browser sign-in/account selection instead of silently acquiring a token.
uv run python scripts/test_entra_mcp.py --login

# Clear all accounts for this tenant/client/API cache and exit; no server needed.
uv run python scripts/test_entra_mcp.py --sign-out

# Verify caching and encryption offline with temporary synthetic data.
uv run python scripts/test_desktop_sign_in.py
```

The same flags work with `scripts/test_entra_identity.py`; both scripts share the
cache when configured with the same IDs. `--account` expects the Microsoft
username, not an email alias. `--login` does not force a password or MFA challenge;
Microsoft may reuse its browser session. `--sign-out` also resets a damaged cache,
but does not revoke issued tokens or clear Microsoft browser sessions. Stop other
running clients before signing out so they cannot write new tokens to the cache.

These scripts acquire a token at startup and then exit after their tests. They
do not run a background renewal service. A future long-running client must call
silent acquisition again before requests when its token needs renewal.

`whoami` takes no employee ID arguments. It reads only the validated bearer-token
context and returns `tenant_id`, `user_object_id`, optional `username`, and
`scopes`. An absent username is allowed; the tenant and object ID identify the
employee. It returns no raw token. This test does not access downstream systems.

### Optional: verify HTTP 403 with the real token too

An edited `scp` claim invalidates a token's signature, so that would test 401,
not scope enforcement. To test 403 without adding another Entra permission,
start a **separate local test server** requiring an ungranted scope.
Leave the normal server unchanged. In a third terminal:

```powershell
$env:ENTRA_AUDIENCE = '4f0eb296-9b95-49fc-a8f8-4139320f5983'
$env:MCP_RESOURCE_URL = 'http://127.0.0.1:8001/mcp'
$env:MCP_REQUIRED_SCOPE = 'mcp.scope_probe_ungranted'
uv run uvicorn enterprise_mcp.server:app --host 127.0.0.1 --port 8001
```

Then in Terminal 2:

```powershell
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp --scope-probe-url http://127.0.0.1:8001/mcp
```

This additional check proves a real Entra token is rejected for insufficient
scope by the HTTP middleware. The offline test separately proves a valid token
missing exactly `mcp.access` is rejected. Without `--scope-probe-url`, the script
explicitly reports the live scope-rejection check as NOT RUN. Stop the extra
server after testing and close its terminal to discard its environment overrides.

If the valid token receives 401, check the server's audience GUID, configured
tenant, access-token version, and signing-key network access. A 403 means the
token was authenticated but lacks the required scope. Do not paste tokens into
logs, tickets, or online token decoders.

## 6. Test server-side OBO access to Microsoft Graph

The `graph_whoami` tool exchanges the validated MCP access token for a delegated
Graph token and calls `/me`. See [Azure setup and OBO test instructions](graph-obo-setup.md)
for the API registration's delegated `User.Read` permission, consent, and private
server credential configuration.

```powershell
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp --graph-obo
```

This proves delegated Graph profile access when the live test passes. It does not
yet search SharePoint or demonstrate document permission trimming.
