from pathlib import Path

from pydantic import AnyHttpUrl

from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from enterprise_mcp.auth.config import (
    AuthConfig,
)

from enterprise_mcp.auth.factory import (
    build_auth_runtime,
)

auth_cofig = AuthConfig.from_env()

auth_runtime = build_auth_runtime(auth_cofig)

mcp = MCPServer(
    "Bobrick Enterprise MCP",

    token_verifier=auth_runtime.verifier,

    auth=auth_runtime.settings,
)

print(
    "Required MCP scopes:",
    mcp.settings.auth.required_scopes,
)

transport_security = TransportSecuritySettings(
    allowed_hosts = [
         "127.0.0.1:*",
        "localhost:*",
        "bobrick-enterprise-mcp-api-dev-hjh6a9gvhdc5f2de.westus3-01.azurewebsites.net",
        ],
    allowed_origins=[
        "http://127.0.0.1:*",
        "http://localhost:*",
    ],
)


app = mcp.streamable_http_app(
    json_response=True,
    transport_security=transport_security,
)