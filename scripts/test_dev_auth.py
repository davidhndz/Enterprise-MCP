from pathlib import Path

from enterprise_mcp.auth.dev_auth import (
    AuthorizationError,
    DevTokenIssuer,
    DevTokenVerifier,
)


PRIVATE_KEY = Path(".dev/keys/private_key.pem")
PUBLIC_KEY = Path(".dev/keys/public_key.pem")


def main() -> None:
    issuer = DevTokenIssuer(PRIVATE_KEY)
    verifier = DevTokenVerifier(PUBLIC_KEY)

    print("========================================")
    print("Bobrick Enterprise MCP - V1B Dev")
    print("========================================")
    print()

    # -----------------------------
    # User A
    # -----------------------------

    user_a_token = issuer.issue_token(
        user_object_id="11111111-1111-1111-1111-111111111111",
        username="david.dev@localhost",
    )

    user_a = verifier.verify_token(user_a_token)

    print("User A token: PASS")
    print(f"  oid:      {user_a.user_object_id}")
    print(f"  tid:      {user_a.tenant_id}")
    print(f"  username: {user_a.username}")
    print(f"  scopes:   {user_a.scopes}")
    print()

    # -----------------------------
    # User B
    # -----------------------------

    user_b_token = issuer.issue_token(
        user_object_id="22222222-2222-2222-2222-222222222222",
        username="restricted.test@localhost",
    )

    user_b = verifier.verify_token(user_b_token)

    print("User B token: PASS")
    print(f"  oid:      {user_b.user_object_id}")
    print(f"  tid:      {user_b.tenant_id}")
    print(f"  username: {user_b.username}")
    print(f"  scopes:   {user_b.scopes}")
    print()

    assert user_a.user_object_id != user_b.user_object_id

    print("User isolation: PASS")
    print()

    # -----------------------------
    # Missing scope
    # -----------------------------

    token_without_scope = issuer.issue_token(
        user_object_id="33333333-3333-3333-3333-333333333333",
        username="no.scope@localhost",
        scopes=(),
    )

    try:
        verifier.verify_token(token_without_scope)

    except AuthorizationError:
        print("Missing scope rejected: PASS")

    else:
        raise AssertionError(
            "Token without mcp.access should have been rejected."
        )

    tampered_token = user_a_token[:-1] + (
        "A" if user_a_token[-1] != "A" else "B"
    )

    try:
        verifier.verify_token(tampered_token)

    except Exception:
        print("Tampered token rejected: PASS")

    else:
        raise AssertionError(
            "Tampered token should have been rejected."
        )

    print()
    print("V1B-dev: PASS")


if __name__ == "__main__":
    main()