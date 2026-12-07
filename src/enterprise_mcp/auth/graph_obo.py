"""Exchange a server-validated MCP assertion for delegated Graph access."""

import asyncio
import json
import os
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

import msal
from mcp.server.auth.provider import AccessToken

from enterprise_mcp.auth.config import AuthConfig


class GraphAccessError(RuntimeError):
    """Safe diagnostic; never contains token endpoint bodies or credentials."""


@dataclass(frozen=True)
class GraphProfile:
    success: bool
    graph_user_id: str
    display_name: str | None
    username: str | None
    tenant_id: str


@dataclass(frozen=True)
class GraphOboConfig:
    tenant_id: str
    client_id: str
    client_secret: str = field(repr=False)

    @classmethod
    def from_env(cls, auth: AuthConfig) -> "GraphOboConfig":
        client_id = os.environ.get("MCP_API_CLIENT_ID", "").strip()
        secret = os.environ.get("MCP_API_CLIENT_SECRET", "").strip()
        if not client_id or not secret:
            raise GraphAccessError(
                "Set MCP_API_CLIENT_ID and MCP_API_CLIENT_SECRET on the server. "
                "See docs/graph-obo-setup.md."
            )
        try:
            if UUID(client_id) != UUID(auth.entra_audience):
                raise ValueError
        except ValueError:
            raise GraphAccessError(
                "MCP_API_CLIENT_ID must match the Entra audience GUID."
            ) from None
        return cls(auth.entra_tenant_id, client_id, secret)


class GraphOboClient:
    def __init__(self, config: GraphOboConfig, required_scope: str) -> None:
        self.config = config
        self.required_scope = required_scope

    async def get_profile(self, caller: AccessToken) -> dict:
        """Only call with get_access_token() from authenticated MCP middleware."""
        claims = caller.claims or {}
        if (
            self.required_scope not in caller.scopes
            or claims.get("tid") != self.config.tenant_id
            or not claims.get("oid")
            or caller.resource != self.config.client_id
        ):
            raise GraphAccessError("A validated delegated MCP caller is required.")
        return await asyncio.to_thread(self._get_profile, caller)

    def _get_profile(self, caller: AccessToken) -> dict:
        # Request-local MSAL cache: no persisted tokens or shared user token state.
        try:
            app = msal.ConfidentialClientApplication(
                client_id=self.config.client_id,
                authority=f"https://login.microsoftonline.com/{self.config.tenant_id}",
                client_credential=self.config.client_secret,
                timeout=15,
                enable_pii_log=False,
            )
            result = app.acquire_token_on_behalf_of(
                user_assertion=caller.token,
                scopes=["https://graph.microsoft.com/User.Read"],
            )
        except Exception:
            raise GraphAccessError(
                "Graph OBO request failed. Check Entra connectivity and server configuration."
            ) from None
        graph_token = result.get("access_token")
        if not isinstance(graph_token, str) or not graph_token:
            # Raw error_description/claims can contain sensitive details.
            codes = result.get("error_codes") or []
            if 65001 in codes:
                message = "Consent is required for the MCP API's delegated Graph User.Read permission."
            elif result.get("claims"):
                message = "Entra requires additional user interaction (Conditional Access/MFA)."
            elif result.get("error") == "invalid_client":
                message = "Check the MCP API client secret value, expiry, and app ID."
            else:
                message = "Check Graph delegated consent, the incoming MCP token, and Entra sign-in logs."
            raise GraphAccessError(f"Graph OBO exchange failed. {message}")

        request = Request(
            "https://graph.microsoft.com/v1.0/me?$select=id,displayName,userPrincipalName",
            headers={"Authorization": f"Bearer {graph_token}", "Accept": "application/json"},
        )
        try:
            with urlopen(request, timeout=15) as response:
                profile = json.load(response)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            raise GraphAccessError(
                f"Graph /me returned HTTP {status}. Check delegated User.Read consent and access policies."
            ) from None
        except (URLError, OSError, ValueError):
            raise GraphAccessError("Graph /me failed due to a network or response error.") from None
        if not isinstance(profile, dict) or profile.get("id") != caller.claims["oid"]:
            raise GraphAccessError("Graph employee identity does not match the validated MCP caller.")
        return {
            "success": True,
            "graph_user_id": profile["id"],
            "display_name": profile.get("displayName"),
            "username": profile.get("userPrincipalName"),
            "tenant_id": self.config.tenant_id,
        }
