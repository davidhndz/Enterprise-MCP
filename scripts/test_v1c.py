import asyncio
from pathlib import Path

import httpx2

from mcp import Client
from mcp.client.streamable_http import (
    streamable_http_client,
)

from enterprise_mcp.auth.dev_auth import (
    DevTokenIssuer,
)


MCP_URL = "http://127.0.0.1:8000/mcp"

PRIVATE_KEY = Path(
    ".dev/keys/private_key.pem"
)


async def auth_probe(
    token: str | None = None,
) -> httpx2.Response:

    headers = {}

    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    async with httpx2.AsyncClient() as client:
        response = await client.get(
            MCP_URL,
            headers=headers,
        )

    return response


async def main() -> None:
    issuer = DevTokenIssuer(
        PRIVATE_KEY
    )

    print(
        "========================================"
    )
    print(
        "Bobrick Enterprise MCP - V1C"
    )
    print(
        "========================================"
    )
    print()

    # --------------------------------------
    # TEST 1 - No token
    # --------------------------------------

    response = await auth_probe()

    print(f"No token: {response.status_code}")
    print(response.text)

    assert response.status_code == 401

    print("Anonymous request rejected: PASS")
    print()

    # --------------------------------------
    # TEST 2 - Tampered token
    # --------------------------------------

    valid_token = issuer.issue_token(
        user_object_id=(
            "11111111-1111-1111-1111-111111111111"
        ),
        username="david.dev@localhost",
    )

    tampered_token = (
        valid_token[:-1]
        + (
            "A"
            if valid_token[-1] != "A"
            else "B"
        )
    )

    response = await auth_probe(
    tampered_token
    )

    print(f"Tampered token: {response.status_code}")
    print(response.text)

    assert response.status_code == 401

    print("Tampered token rejected: PASS")
    print()

    # --------------------------------------
    # TEST 3 - Valid identity, bad scope
    # --------------------------------------

    no_scope_token = issuer.issue_token(
        user_object_id=(
            "22222222-2222-2222-2222-222222222222"
        ),
        username="no.scope@localhost",
        scopes=(),
    )

    response = await auth_probe(
    no_scope_token
    )

    print(f"Missing scope: {response.status_code}")
    print(response.text)
    print(
        "WWW-Authenticate:",
        response.headers.get("www-authenticate"),
    )

    assert response.status_code == 403

    assert response.json()["error"] == "insufficient_scope"

    print("Unauthorized scope rejected: PASS")
    print()

    # --------------------------------------
    # TEST 4 - Proper authenticated MCP
    # --------------------------------------

    http_client = httpx2.AsyncClient(
        headers={
            "Authorization": (
                f"Bearer {valid_token}"
            )
        }
    )

    async with http_client:

        transport = streamable_http_client(
            MCP_URL,
            http_client=http_client,
        )

        async with Client(
            transport
        ) as client:

            tools = await client.list_tools()

            print(
                "Authenticated MCP connection: PASS"
            )

            print(
                f"Tools discovered: {len(tools.tools)}"
            )

            assert len(tools.tools) == 0

    print()
    print(
        "V1C: PASS"
    )


if __name__ == "__main__":
    asyncio.run(main())