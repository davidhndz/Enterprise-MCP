from dataclasses import dataclass

from pydantic import AnyHttpUrl

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings

from enterprise_mcp.auth.config import (
    AuthConfig,
    AuthMode,
)

from enterprise_mcp.auth.mcp_token_verifier import (
    McpDevTokenVerifier,
)

from enterprise_mcp.auth.entra_token_verifier import (
    EntraTokenVerifier
)

@dataclass(frozen=True)
class AuthRuntime:
    verifier: TokenVerifier
    settings: AuthSettings

def build_auth_runtime(config: AuthConfig) -> AuthRuntime:
    if config.mode is AuthMode.DEV:
        return _build_dev_auth(config)

    if config.mode is AuthMode.ENTRA:
        return _build_entra_auth(config)

    raise RuntimeError(f"Unsupported AUTH_MODE '{config.mode}'")


def _build_dev_auth(config: AuthConfig) -> AuthRuntime:
    if config.dev_issuer is None: 
        raise RuntimeError("DEV_AUTH_ISSUER environment variable is not set.")

    if config.dev_public_key_path is None:
        raise RuntimeError("DEV_AUTH_PUBLIC_KEY_PATH environment variable is not set.")

    if not config.dev_public_key_path.exists():
        raise RuntimeError(
            f"DEV_AUTH_PUBLIC_KEY_PATH '{config.dev_public_key_path}' does not exist."
        )

    verifier = McpDevTokenVerifier(
        public_key_path=config.dev_public_key_path,
        issuer =config.dev_issuer,
        audience = config.resource_url,)

    settings = AuthSettings(
        issuer_url=AnyHttpUrl(config.dev_issuer),
        resource_server_url=AnyHttpUrl(config.resource_url),
        required_scopes=[config.required_scope],
        validate_token_resource=True,
    )

    return AuthRuntime(
        verifier=verifier,
        settings=settings,)


def _build_entra_auth(config: AuthConfig) -> AuthRuntime:
    if not config.entra_tenant_id:
        raise RuntimeError(
            "ENTRA_TENANT_ID is required."
        )

    if not config.entra_audience:
        raise RuntimeError(
            "ENTRA_AUDIENCE is required."
        )

    issuer = (
        "https://login.microsoftonline.com/"
        f"{config.entra_tenant_id}/v2.0"
    )

    verifier = EntraTokenVerifier(
        tenant_id=config.entra_tenant_id,
        audience=config.entra_audience,
    )

    settings = AuthSettings(
        issuer_url=AnyHttpUrl(issuer),
        resource_server_url=AnyHttpUrl(
            config.resource_url
        ),
        required_scopes=[
            config.required_scope
        ],
        validate_token_resource=False,
    )

    return AuthRuntime(
        verifier=verifier,
        settings=settings,
    )

    