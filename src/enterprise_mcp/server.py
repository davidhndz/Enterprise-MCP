from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from enterprise_mcp.auth.config import AuthConfig
from enterprise_mcp.auth.factory import build_auth_runtime
from enterprise_mcp.auth.identity_context import IdentityContext
from enterprise_mcp.auth.graph_obo import GraphOboClient, GraphOboConfig, GraphProfile


def create_app(config: AuthConfig | None = None) -> Starlette:
    """Build an authenticated MCP app; explicit config also supports isolated tests."""
    config = config or AuthConfig.from_env()
    runtime = build_auth_runtime(config)
    mcp = MCPServer(
        "Bobrick Enterprise MCP",
        token_verifier=runtime.verifier,
        auth=runtime.settings,
    )

    @mcp.tool()
    async def whoami() -> IdentityContext:
        """Return the calling employee's identity from the validated access token."""
        token = get_access_token()
        if token is None:
            raise PermissionError("An authenticated employee is required.")
        if config.required_scope not in token.scopes:
            raise PermissionError("The required MCP scope is missing.")
        claims = token.claims or {}
        if not claims.get("tid") or not claims.get("oid"):
            raise PermissionError("The validated token has no employee identity.")
        return IdentityContext(
            tenant_id=claims["tid"],
            user_object_id=claims["oid"],
            username=claims.get("preferred_username"),
            scopes=tuple(token.scopes),
        )

    @mcp.tool()
    async def graph_whoami() -> GraphProfile:
        """Test delegated Graph OBO access and return the caller's Graph profile. No document search."""
        token = get_access_token()
        if token is None:
            raise PermissionError("An authenticated employee is required.")
        # Lazy configuration keeps existing identity tools usable before Azure setup.
        graph = GraphOboClient(GraphOboConfig.from_env(config), config.required_scope)
        return GraphProfile(**await graph.get_profile(token))

    return mcp.streamable_http_app(
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[
                "127.0.0.1:*",
                "localhost:*",
                "bobrick-enterprise-mcp-api-dev-hjh6a9gvhdc5f2de.westus3-01.azurewebsites.net",
            ],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"],
        ),
    )


app = create_app()
