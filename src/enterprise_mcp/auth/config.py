import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AuthConfig:
    """Configuration for the server's Microsoft Entra authentication."""

    resource_url: str
    required_scope: str
    entra_tenant_id: str
    entra_audience: str

    @classmethod
    def from_env(cls) -> "AuthConfig":
        tenant_id = os.environ.get("ENTRA_TENANT_ID", "").strip()
        audience = os.environ.get("ENTRA_AUDIENCE", "").strip()
        resource_url = os.environ.get("MCP_RESOURCE_URL", "http://127.0.0.1:8000/mcp").strip()
        required_scope = os.environ.get("MCP_REQUIRED_SCOPE", "mcp.access").strip()

        for name, value in (
            ("ENTRA_TENANT_ID", tenant_id),
            ("ENTRA_AUDIENCE", audience),
            ("MCP_RESOURCE_URL", resource_url),
            ("MCP_REQUIRED_SCOPE", required_scope),
        ):
            if not value:
                raise RuntimeError(f"{name} is required.")

        return cls(
            resource_url=resource_url,
            required_scope=required_scope,
            entra_tenant_id=tenant_id,
            entra_audience=audience,
        )
