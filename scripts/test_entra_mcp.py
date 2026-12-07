"""Interactive Entra -> MCP authentication test. Run from the repository root."""

import argparse
import asyncio
import base64
import json
import os
from urllib.parse import urlparse

import httpx2
import jwt
from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from enterprise_mcp.auth.desktop_sign_in import DesktopSignIn, add_sign_in_arguments


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def check_url(url: str) -> str:
    parsed = urlparse(url)
    require(
        parsed.scheme == "https"
        or (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}),
        "Use HTTPS, or HTTP on localhost only.",
    )
    require(not parsed.username and not parsed.password, "URL credentials are not supported.")
    return url


def tamper_signature(token: str) -> str:
    """Flip signature bytes, avoiding ineffective changes to base64 padding bits."""
    header, payload, signature = token.split(".")
    raw = bytearray(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)))
    raw[0] ^= 1
    signature = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    return f"{header}.{payload}.{signature}"


async def probe(url: str, token: str | None, expected: int, label: str) -> None:
    headers = {"Accept": "application/json, text/event-stream"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    async with httpx2.AsyncClient(timeout=30, follow_redirects=False) as http:
        response = await http.get(url, headers=headers)
    require(
        response.status_code == expected,
        f"{label}: expected HTTP {expected}, received {response.status_code}. "
        "Check the server terminal, audience, token version, and scope configuration.",
    )
    if expected == 403:
        require(response.json().get("error") == "insufficient_scope", "Unexpected scope error.")
    print(f"{label}: PASS (HTTP {expected})")


async def run(url: str, scope_probe_url: str | None, graph_obo: bool = False,
              *, sign_in: DesktopSignIn, account: str | None = None, force_login: bool = False) -> None:
    # Check that the endpoint is protected before opening the browser.
    await probe(url, None, 401, "Missing token rejected")
    await probe(url, "not-a-valid-token", 401, "Malformed token rejected")

    tenant, api = sign_in.tenant_id, sign_in.api_client_id
    result = await asyncio.to_thread(
        sign_in.acquire, account=account, force_login=force_login,
    )
    token = result["access_token"]
    # These hints explain configuration failures; only the server validates identity.
    hints = jwt.decode(token, options={"verify_signature": False})
    print(
        "Access-token format (unverified diagnostic only): "
        f"version={hints.get('ver')}, audience={hints.get('aud')}"
    )
    if hints.get("ver") != "2.0":
        raise RuntimeError(
            "The MCP server requires a v2 access token. In the MCP API app "
            "registration manifest, set api.requestedAccessTokenVersion to 2, "
            "save, then rerun this test to acquire a fresh token. "
            "Do not change the Local Client registration for this setting."
        )
    if hints.get("aud") != api:
        raise RuntimeError("Access-token audience does not match MCP_API_CLIENT_ID.")
    # The ID token provides an independent comparison; it is never sent to MCP.
    expected_identity = result.get("id_token_claims", {})
    require(bool(expected_identity.get("oid")), "Sign-in returned no employee object ID.")
    require(expected_identity.get("tid", "").lower() == tenant.lower(), "Unexpected sign-in tenant.")
    await probe(url, tamper_signature(token), 401, "Tampered signature rejected")

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"}, timeout=30,
    ) as http:
        async with Client(streamable_http_client(url, http_client=http)) as mcp:
            tools = await mcp.list_tools()
            require(any(tool.name == "whoami" for tool in tools.tools), "whoami is not registered.")
            response = await mcp.call_tool("whoami", {})
            require(not response.is_error, "whoami returned an error; check the server terminal.")
            identity = response.structured_content
            require(isinstance(identity, dict), "whoami did not return structured identity.")
            require(
                identity.get("user_object_id", "").lower() == expected_identity["oid"].lower(),
                "Server identity does not match the signed-in employee.",
            )
            require(identity.get("tenant_id", "").lower() == tenant.lower(), "Server tenant mismatch.")
            require("mcp.access" in identity.get("scopes", []), "Server identity lacks mcp.access.")
            print("Authenticated MCP connection and whoami: PASS")
            print(json.dumps(identity, indent=2))

            if graph_obo:
                response = await mcp.call_tool("graph_whoami", {})
                if response.is_error:
                    for content in response.content:
                        if getattr(content, "type", None) == "text":
                            print(content.text)
                    raise RuntimeError("Graph OBO test failed; see the diagnostic above and docs/graph-obo-setup.md.")
                profile = response.structured_content
                require(isinstance(profile, dict) and profile.get("success") is True, "Invalid Graph response.")
                require(profile.get("graph_user_id", "").lower() == expected_identity["oid"].lower(), "Graph identity mismatch.")
                require(profile.get("tenant_id", "").lower() == tenant.lower(), "Graph tenant mismatch.")
                print("Entra -> MCP -> OBO -> Graph /me: PASS")
                print(json.dumps(profile, indent=2))

    if scope_probe_url:
        await probe(scope_probe_url, token, 403, "Missing required scope rejected")
    else:
        print("Live scope rejection: NOT RUN (use --scope-probe-url; see README).")
    print("Entra -> MCP identity test: PASS")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.environ.get("MCP_RESOURCE_URL", "http://127.0.0.1:8000/mcp"))
    parser.add_argument("--scope-probe-url", help="Local test server requiring an additional ungranted scope.")
    parser.add_argument("--graph-obo", action="store_true", help="Also call graph_whoami to test server-side delegated Graph access.")
    add_sign_in_arguments(parser)
    args = parser.parse_args()
    try:
        sign_in = DesktopSignIn.from_env()
        if args.sign_out:
            sign_in.sign_out()
            return
        asyncio.run(run(check_url(args.url), check_url(args.scope_probe_url) if args.scope_probe_url else None,
                        args.graph_obo, sign_in=sign_in, account=args.account, force_login=args.login))
    except RuntimeError as exc:
        parser.exit(1, f"Test failed: {exc}\n")


if __name__ == "__main__":
    main()
