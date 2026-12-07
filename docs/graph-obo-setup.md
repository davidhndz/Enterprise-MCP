# Delegated Microsoft Graph OBO: first milestone

The server now exposes `graph_whoami`. The local client still requests only the
MCP API's `mcp.access` scope. MCP validates that token, uses it as an OBO assertion,
and calls Graph `/me` with the resulting delegated Graph access token. Neither
access token nor the client secret is returned by the tool.

This proves Graph connectivity and employee identity, not SharePoint access or
document permission trimming. Search and file download come next.

## Azure / Entra configuration

In Microsoft Entra admin center, open **App registrations → Bobrick Enterprise
MCP API - Dev** (client ID `4f0eb296-9b95-49fc-a8f8-4139320f5983`). These changes
belong to the **API registration**, not the Local Client registration.

1. Under **API permissions → Add a permission → Microsoft Graph → Delegated
   permissions**, add `User.Read` if missing. Do not choose Application permissions.
2. Obtain consent for this downstream permission before calling OBO. A tenant
   administrator can use **Grant admin consent** on this API registration. Adding
   a permission entry alone does not grant consent. Do not grant all listed
   permissions blindly if this app's configuration has changed.
3. Under **Certificates & secrets → Client secrets → New client secret**, create
   a short-lived POC secret. Copy its **Value**, not its Secret ID, into the
   server's private `.env` as `MCP_API_CLIENT_SECRET`. Do not send it in chat.
   A certificate is a future alternative; this POC implementation uses a secret.
4. Keep `api.requestedAccessTokenVersion` at `2` and the exposed `mcp.access`
   scope unchanged. Keep the Local Client's existing delegated MCP permission
   and localhost interactive redirect configuration. No Graph permission or
   secret is needed on the Local Client for this flow.

The API already had delegated Graph `User.Read` configured and token version 2
when inspected on 2026-11-23. No API client credentials existed at that inspection.
Consent is a separate check; see the actual execution report for changes made.

## Private server configuration

Preserve the existing `.env` entries and add the API credential:

```dotenv
MCP_API_CLIENT_ID=4f0eb296-9b95-49fc-a8f8-4139320f5983
ENTRA_AUDIENCE=4f0eb296-9b95-49fc-a8f8-4139320f5983
MCP_API_CLIENT_SECRET=<API secret VALUE>
```

`MCP_API_CLIENT_ID` must equal the API audience GUID. The secret must belong to
that same registration. `.env` is ignored by Git. The local interactive client
does not read or send the secret; only the server's OBO client uses it.

For an Azure-hosted server, set these values in its private application settings
(or a Key Vault reference), restart it, and target that server URL. This change
does not deploy the local code or update hosted application settings.

## Run locally

Terminal 1, from the repository root:

```powershell
uv run uvicorn enterprise_mcp.server:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp --graph-obo
```

Complete fresh employee sign-in. Success includes:

```text
Authenticated MCP connection and whoami: PASS
Entra -> MCP -> OBO -> Graph /me: PASS
```

The script compares Graph's returned employee ID to the signed-in employee and
checks the tenant. Tokens remain in memory. MSAL OBO uses a request-local cache,
with synchronous MSAL and Graph I/O run off the event loop. This intentionally
simple POC performs another exchange on each tool invocation.

## Troubleshooting

| Failure | Check |
| --- | --- |
| Missing configuration | API app ID and secret on the server, then restart |
| Invalid client | Secret **Value**, expiry, and matching API registration |
| Consent required / AADSTS65001 | Delegated Graph `User.Read` consent on the API registration |
| Additional interaction required | Conditional Access/MFA policy; claims-challenge propagation is not implemented in this POC |
| MCP HTTP 401/403 | Existing audience, tenant, v2 token, and `mcp.access` settings |
| Graph HTTP 403 | Downstream consent and access policy; MCP authentication alone does not grant Graph access |

The tool deliberately excludes raw token endpoint descriptions, claims challenges,
and Graph error bodies from errors. Use Entra sign-in logs for detailed diagnosis.

## Offline verification

```powershell
uv run python scripts/test_graph_obo.py
uv run python scripts/test_entra_token_verifier.py
uv run python scripts/test_entra_mcp_offline.py
```

These tests do not prove a live exchange. The OBO tests mock MSAL and Graph and
verify assertion forwarding, user isolation, failure behavior, and token secrecy.

## Next milestone

After `/me` passes, add the delegated permission needed for SharePoint search
(`Files.Read.All`), obtain consent, and implement a fixed-folder search tool.
The current OBO probe requests only `https://graph.microsoft.com/User.Read`;
granting file permissions alone will not make this probe search files.

References:

- [Microsoft OBO flow and consent](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow)
- [MSAL Python token acquisition](https://learn.microsoft.com/en-us/entra/msal/python/getting-started/acquiring-tokens)
- [Graph /me and User.Read](https://learn.microsoft.com/en-us/graph/api/user-get?view=graph-rest-1.0)
