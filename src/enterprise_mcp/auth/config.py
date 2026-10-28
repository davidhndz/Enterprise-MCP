import os

from dataclasses import dataclass 
from enum import StrEnum
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

class AuthMode(StrEnum):
    DEV = "dev"
    ENTRA = "entra"

@dataclass(frozen=True)
class AuthConfig:
    mode: AuthMode

    resource_url: str
    required_scope: str
    dev_issuer: str | None = None
    dev_public_key_path: Path | None = None

    entra_tenant_id: str | None = None
    entra_audience: str | None = None

    @classmethod

    def from_env(cls) -> "AuthConfig":
        raw_mode = os.environ.get("AUTH_MODE")

        if not raw_mode:
            raise ValueError("AUTH_MODE environment variable is not set.")

        try: 
            mode = AuthMode(raw_mode.lower())
        except ValueError as exc:
            raise ValueError(
                f"Invalid AUTH_MODE '{raw_mode}'. Must be one of {[m.value for m in AuthMode]}"
            ) from exc

        resource_url = os.environ.get("MCP_RESOURCE_URL", "http://127.0.0.1:8000/mcp")

        required_scope = os.environ.get("MCP_REQUIRED_SCOPE", "mcp.access")

        if mode is AuthMode.DEV:
            return cls(
                mode = mode,
                resource_url = resource_url,
                required_scope = required_scope,
                dev_issuer = os.environ.get('DEV_AUTH_ISSUER', "http://localhost/dev-auth"),
                dev_public_key_path = Path(os.environ.get('DEV_AUTH_PUBLIC_KEY_PATH', ".dev/keys/public_key.pem")),

            )
        if mode is AuthMode.ENTRA:
            tenant_id = os.environ.get(
                "ENTRA_TENANT_ID"
            )

            audience = os.environ.get(
                "ENTRA_AUDIENCE"
            )

            if not tenant_id:
                raise RuntimeError(
                    "ENTRA_TENANT_ID is required "
                    "when AUTH_MODE=entra."
                )

            if not audience:
                raise RuntimeError(
                    "ENTRA_AUDIENCE is required "
                    "when AUTH_MODE=entra."
                )

            return cls(
                mode=mode,
                resource_url=resource_url,
                required_scope=required_scope,
                entra_tenant_id=tenant_id,
                entra_audience=audience,
            )

        raise RuntimeError(
            f"Unhandled authentication mode: {mode}"
        )
