import os
import sys
import argparse

from enterprise_mcp.auth.desktop_sign_in import DesktopSignIn, add_sign_in_arguments

from dotenv import load_dotenv

load_dotenv()

TENANT_ID = os.environ.get("ENTRA_TENANT_ID")
API_CLIENT_ID = os.environ.get("MCP_API_CLIENT_ID")
LOCAL_CLIENT_ID = os.environ.get("MCP_LOCAL_CLIENT_ID")

def require_config() -> None:
    missing = []
    if not TENANT_ID:
        missing.append("ENTRA_TENANT_ID")
    if not API_CLIENT_ID:
        missing.append("MCP_API_CLIENT_ID")
    if not LOCAL_CLIENT_ID:
        missing.append("MCP_LOCAL_CLIENT_ID")

    if missing:
        for var in missing:
            print(f"Missing required environment variable: {var}")
        sys.exit(1)

def main() -> None:
    parser = argparse.ArgumentParser(description="Test Microsoft Entra sign-in with an encrypted local cache.")
    add_sign_in_arguments(parser)
    args = parser.parse_args()
    require_config()
    try:
        sign_in = DesktopSignIn.from_env()
        if args.sign_out:
            sign_in.sign_out()
            return
        result = sign_in.acquire(account=args.account, force_login=args.login)
    except RuntimeError as exc:
        parser.exit(1, f"Sign-in failed: {exc}\n")

    claims = result.get("id_token_claims", {})

    print()
    print("========================================")
    print("Bobrick Enterprise MCP - V1B")
    print("========================================")
    print()
    print("Entra authentication: PASS")
    print()
    print(f"Name:       {claims.get('name')}")
    print(f"Username:   {claims.get('preferred_username')}")
    print(f"Object ID:  {claims.get('oid')}")
    print(f"Tenant ID:  {claims.get('tid')}")
    print()
    print(f"Scope:      {result.get('scope')}")
    print("Access token acquired: YES")
    print()
    print("V1B: PASS")

if __name__ == "__main__":
    main()

