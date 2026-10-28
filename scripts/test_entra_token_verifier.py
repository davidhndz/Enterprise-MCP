
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from enterprise_mcp.auth.entra_token_verifier import (
    EntraTokenVerifier,
)


TENANT_ID = str(uuid4())
USER_ID = str(uuid4())
CLIENT_ID = str(uuid4())

AUDIENCE = "api://test-mcp-api"
ISSUER = (
    f"https://login.microsoftonline.com/"
    f"{TENANT_ID}/v2.0"
)

PRIVATE_KEY = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048,
)

PUBLIC_KEY = PRIVATE_KEY.public_key()


def make_token(**overrides):
    now = datetime.now(timezone.utc)

    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "tid": TENANT_ID,
        "oid": USER_ID,
        "azp": CLIENT_ID,
        "ver": "2.0",
        "scp": "mcp.access",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=15),
    }

    claims.update(overrides)

    return jwt.encode(
        claims,
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def make_verifier():
    verifier = EntraTokenVerifier(
        tenant_id=TENANT_ID,
        audience=AUDIENCE,
    )

    # No Microsoft network request during unit tests.
    mock_key = type(
        "TestSigningKey",
        (),
        {"key": PUBLIC_KEY},
    )()

    verifier._jwks_client.get_signing_key_from_jwt = (
        lambda token: mock_key
    )

    return verifier


async def run_tests():
    verifier = make_verifier()

    valid = await verifier.verify_token(
        make_token()
    )

    assert valid is not None
    assert valid.subject == USER_ID
    assert valid.client_id == CLIENT_ID
    assert "mcp.access" in valid.scopes
    print("Valid token: PASS")

    wrong_audience = await verifier.verify_token(
        make_token(aud="api://wrong-api")
    )
    assert wrong_audience is None
    print("Wrong audience: PASS")

    wrong_issuer = await verifier.verify_token(
        make_token(
            iss="https://evil.example/v2.0"
        )
    )
    assert wrong_issuer is None
    print("Wrong issuer: PASS")

    expired = await verifier.verify_token(
        make_token(
            exp=datetime.now(timezone.utc)
            - timedelta(minutes=5)
        )
    )
    assert expired is None
    print("Expired token: PASS")

    wrong_tenant = await verifier.verify_token(
        make_token(tid=str(uuid4()))
    )
    assert wrong_tenant is None
    print("Wrong tenant: PASS")

    wrong_version = await verifier.verify_token(
        make_token(ver="1.0")
    )
    assert wrong_version is None
    print("Wrong token version: PASS")

    missing_scopes = await verifier.verify_token(
        make_token(scp="")
    )
    assert missing_scopes is None
    print("Missing delegated scopes: PASS")

    original = make_token()
    parts = original.split(".")
    parts[1] = parts[1][::-1]

    tampered = await verifier.verify_token(
        ".".join(parts)
    )
    assert tampered is None
    print("Tampered token: PASS")

    # An otherwise valid token with the wrong scope
    # passes cryptographic verification.
    # The MCP middleware rejects it for missing
    # the required mcp.access scope.
    other_scope = await verifier.verify_token(
        make_token(scp="other.scope")
    )
    assert other_scope is not None
    assert "mcp.access" not in other_scope.scopes
    print("Scope separation: PASS")

    print("\nEntraTokenVerifier unit tests: PASS")


if __name__ == "__main__":
    asyncio.run(run_tests())
