import os
import sys

import msal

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
    require_config()

    authority = f"https://login.microsoftonline.com/{TENANT_ID}"

    scopes = [f"api://{API_CLIENT_ID}/mcp.access"]

    client = msal.PublicClientApplication(
        client_id=LOCAL_CLIENT_ID,
        authority=authority,
    )

    print("Opening Microsoft Entra sign-in...")
    print()

    result = client.acquire_token_interactive(
        scopes=scopes
    )

    if "access_token" not in result:
        print("Authentication failed.")
        print()
        print(f"Error: {result.get('error')}")
        print(f"Description: {result.get('error_description')}")
        print(f"Correlation ID: {result.get('correlation_id')}")
        sys.exit(1)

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

