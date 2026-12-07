"""Exercise real Entra verification, HTTP authorization, and whoami without Microsoft sign-in.

Only signing-key discovery is mocked. Tokens use temporary RSA test keys.
No test key or authentication bypass is installed in the running server.
"""

import asyncio
import importlib
import io
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from enterprise_mcp.auth.config import AuthConfig


async def main() -> None:
    tenant, audience, employee, second_employee, client_id = (str(uuid4()) for _ in range(5))
    issuer = f"https://login.microsoftonline.com/{tenant}/v2.0"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def token(signing_key=key, **overrides) -> str:
        now = datetime.now(timezone.utc)
        claims = {
            "iss": issuer, "aud": audience, "tid": tenant, "oid": employee,
            "azp": client_id, "ver": "2.0", "scp": "mcp.access",
            "iat": now, "nbf": now, "exp": now + timedelta(minutes=10),
            "preferred_username": "employee@example.test",
        }
        claims.update(overrides)
        return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "offline-test"})

    config = AuthConfig(
        resource_url="http://127.0.0.1:8000/mcp",
        required_scope="mcp.access", entra_tenant_id=tenant, entra_audience=audience,
    )
    with patch.dict(os.environ, {
        "ENTRA_TENANT_ID": tenant, "ENTRA_AUDIENCE": audience,
    }):
        module = importlib.import_module("enterprise_mcp.server")
        app = module.create_app(config)

    def signing_key(_self, _token):
        return SimpleNamespace(key=key.public_key())

    with patch("jwt.PyJWKClient.get_signing_key_from_jwt", signing_key):
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://127.0.0.1:8000", timeout=15,
            ) as http:
                cases = [
                    ("Missing token", None, 401),
                    ("Malformed token", "not-a-token", 401),
                    ("Invalid signature", token(signing_key=other_key), 401),
                    ("Wrong audience", token(aud=str(uuid4())), 401),
                    ("Wrong issuer", token(iss="https://invalid.example/v2.0"), 401),
                    ("Wrong tenant", token(tid=str(uuid4())), 401),
                    ("Expired token", token(exp=datetime.now(timezone.utc) - timedelta(minutes=5)), 401),
                    ("Wrong version", token(ver="1.0"), 401),
                    ("No delegated scopes", token(scp=""), 401),
                    ("Missing mcp.access", token(scp="other.scope"), 403),
                ]
                for label, value, expected in cases:
                    headers = {"Authorization": f"Bearer {value}"} if value is not None else {}
                    response = await http.get("/mcp", headers=headers)
                    assert response.status_code == expected, (label, response.status_code)
                    if expected == 403:
                        assert response.json()["error"] == "insufficient_scope"
                    print(f"{label}: PASS (HTTP {expected})")

                async def whoami(value: str):
                    # The same server sees two different employees in separate MCP sessions.
                    http.headers["Authorization"] = f"Bearer {value}"
                    async with Client(streamable_http_client(config.resource_url, http_client=http)) as mcp:
                        tools = await mcp.list_tools()
                        assert "whoami" in {tool.name for tool in tools.tools}
                        result = await mcp.call_tool("whoami", {})
                        assert not result.is_error
                        identity = result.structured_content
                        assert "token" not in identity and "access_token" not in identity
                        assert identity["tenant_id"] == tenant
                        assert identity["scopes"] == ["mcp.access"]
                        return identity

                first = await whoami(token())
                assert first["user_object_id"] == employee
                assert first["username"] == "employee@example.test"
                second = await whoami(token(oid=second_employee, preferred_username=None))
                assert second["user_object_id"] == second_employee
                assert second["username"] is None
                print("Valid tokens -> MCP -> whoami, with isolated employee identities: PASS")

                # Real HTTP authorization and tool routing; only downstream calls mocked.
                with patch.dict(os.environ, {
                    "MCP_API_CLIENT_ID": audience,
                    "MCP_API_CLIENT_SECRET": "offline-secret",
                }), patch("enterprise_mcp.auth.graph_obo.msal.ConfidentialClientApplication") as factory, \
                        patch("enterprise_mcp.auth.graph_obo.urlopen") as graph_http:
                    exchange = factory.return_value.acquire_token_on_behalf_of
                    exchange.return_value = {"access_token": "offline-graph-token"}
                    for user_id in (employee, second_employee):
                        assertion = token(oid=user_id)
                        graph_http.return_value.__enter__.return_value = io.BytesIO(
                            json.dumps({"id": user_id}).encode()
                        )
                        http.headers["Authorization"] = f"Bearer {assertion}"
                        async with Client(streamable_http_client(config.resource_url, http_client=http)) as mcp:
                            result = await mcp.call_tool("graph_whoami", {})
                            assert not result.is_error, result
                            assert result.structured_content["graph_user_id"] == user_id
                            assert "offline-graph-token" not in result.model_dump_json()
                        assert exchange.call_args.kwargs["user_assertion"] == assertion
                    assert factory.call_count == 2
                    print("MCP -> OBO -> Graph tool routing and per-user assertions: PASS (downstream mocked)")

    print("Offline Entra MCP integration tests: PASS (Microsoft key discovery mocked)")


if __name__ == "__main__":
    asyncio.run(main())
