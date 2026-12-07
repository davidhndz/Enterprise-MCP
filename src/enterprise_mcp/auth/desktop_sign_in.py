"""Windows desktop sign-in with a user-encrypted, application-scoped cache."""

import argparse
import os
import sys
from pathlib import Path
from uuid import UUID

import msal
from msal_extensions import FilePersistenceWithDataProtection, PersistedTokenCache
from msal_extensions.token_cache import CrossPlatLock


class SignInError(RuntimeError):
    """A safe diagnostic that contains no token or library response."""


def add_sign_in_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--account", help="Microsoft username to use; required when multiple accounts are cached.")
    parser.add_argument("--login", action="store_true", help="Open browser sign-in instead of using a cached token.")
    parser.add_argument("--sign-out", action="store_true", help="Clear this tenant/client's local cache and exit (does not revoke tokens).")


class DesktopSignIn:
    def __init__(self, tenant_id: str, client_id: str, api_client_id: str):
        self.tenant_id = str(UUID(tenant_id))
        self.client_id = str(UUID(client_id))
        self.api_client_id = str(UUID(api_client_id))
        self.scopes = [f"api://{self.api_client_id}/mcp.access"]
        if sys.platform != "win32":
            raise RuntimeError("Persistent sign-in currently requires Windows DPAPI; no plaintext fallback is allowed.")
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data or not Path(local_app_data).is_absolute():
            raise RuntimeError("LOCALAPPDATA must identify your Windows local application-data directory.")
        # Separate tenants, public clients, and APIs; never store credentials in the repo.
        self.cache_path = (Path(local_app_data) / "Bobrick" / "EnterpriseMCP" /
                           self.tenant_id / self.client_id / self.api_client_id / "tokens.bin")
        try:
            self.persistence = FilePersistenceWithDataProtection(str(self.cache_path))
            self.cache = PersistedTokenCache(self.persistence)
        except Exception:
            raise RuntimeError("Unable to initialize encrypted sign-in storage. No plaintext cache was created.") from None

    @classmethod
    def from_env(cls):
        names = ("ENTRA_TENANT_ID", "MCP_LOCAL_CLIENT_ID", "MCP_API_CLIENT_ID")
        values = [os.environ.get(name, "").strip() for name in names]
        missing = [name for name, value in zip(names, values) if not value]
        if missing:
            raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")
        try:
            return cls(*values)
        except ValueError:
            raise RuntimeError("Entra tenant and application IDs must be GUIDs.") from None

    def sign_out(self) -> None:
        """Reset even an unreadable cache, using the same lock as MSAL Extensions."""
        try:
            with CrossPlatLock(str(self.cache_path) + ".lockfile"):
                self.persistence.save("{}")
        except Exception:
            raise RuntimeError("Unable to clear the encrypted sign-in cache.") from None
        print("Local sign-in cache cleared for this tenant and client/API. Issued tokens and browser sessions are not revoked.")

    def acquire(self, *, account: str | None = None, force_login: bool = False) -> dict:
        try:
            return self._acquire(account=account, force_login=force_login)
        except SignInError:
            raise
        except Exception:
            # Never print MSAL responses, tokens, or storage exception payloads.
            raise RuntimeError("Sign-in or encrypted cache access failed. Check connectivity and Windows profile access; use --sign-out to reset a damaged cache.") from None

    def _acquire(self, *, account: str | None, force_login: bool) -> dict:
        client = msal.PublicClientApplication(
            client_id=self.client_id,
            authority=f"https://login.microsoftonline.com/{self.tenant_id}",
            token_cache=self.cache,
        )
        accounts = client.get_accounts(username=account) if account else client.get_accounts()
        if len(accounts) > 1 and not force_login:
            raise SignInError("Multiple accounts are cached. Choose --account your.name@company.com or use --login to select an account in the browser.")
        chosen = accounts[0] if len(accounts) == 1 else None
        if chosen and not force_login:
            result = client.acquire_token_silent(self.scopes, account=chosen)
            if result and "access_token" in result:
                print("Using cached sign-in (token reused or silently renewed).")
                return result
        print("Opening Microsoft Entra sign-in...")
        options = {"login_hint": account or chosen["username"]} if account or chosen else {"prompt": "select_account"}
        if force_login:
            options["prompt"] = "select_account"
        result = client.acquire_token_interactive(scopes=self.scopes, **options)
        if "access_token" not in result:
            raise SignInError("Microsoft sign-in did not return an access token. Check the browser and tenant consent requirements.")
        if account and result.get("id_token_claims", {}).get("preferred_username", "").casefold() != account.casefold():
            raise SignInError("The signed-in account does not match --account. Retry with the intended Microsoft username.")
        print("Sign-in saved in the Windows-encrypted cache.")
        return result
