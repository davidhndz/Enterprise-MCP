from dataclasses import dataclass

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

from enterprise_mcp.auth.config import AuthConfig
from enterprise_mcp.auth.entra_token_verifier import EntraTokenVerifier


@dataclass(frozen=True)
class AuthRuntime:
    verifier: TokenVerifier
    settings: AuthSettings


def build_auth_runtime(config: AuthConfig) -> AuthRuntime:
    """Use Microsoft Entra as the server's only token authority."""
    issuer = f"https://login.microsoftonline.com/{config.entra_tenant_id}/v2.0"
    return AuthRuntime(
        verifier=EntraTokenVerifier(
            tenant_id=config.entra_tenant_id,
            audience=config.entra_audience,
        ),
        settings=AuthSettings(
            issuer_url=AnyHttpUrl(issuer),
            resource_server_url=AnyHttpUrl(config.resource_url),
            required_scopes=[config.required_scope],
            # Entra's API audience is validated by EntraTokenVerifier. It is
            # the API client ID, rather than the MCP HTTP endpoint URL.
            validate_token_resource=False,
        ),
    )
