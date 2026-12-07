"""Offline sign-in tests; real DPAPI uses temporary synthetic credentials only."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from enterprise_mcp.auth.desktop_sign_in import DesktopSignIn

TENANT = "11111111-1111-1111-1111-111111111111"
CLIENT = "22222222-2222-2222-2222-222222222222"
API = "33333333-3333-3333-3333-333333333333"


@unittest.skipUnless(sys.platform == "win32", "Windows DPAPI required")
class DesktopSignInTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        env = patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.sign_in = DesktopSignIn(TENANT, CLIENT, API)
        factory = patch("enterprise_mcp.auth.desktop_sign_in.msal.PublicClientApplication")
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        self.client = self.factory.return_value
        self.client.get_accounts.return_value = []
        self.account = {"username": "employee@example.test"}
        self.result = {"access_token": "access-sentinel", "id_token_claims": {
            "preferred_username": "employee@example.test"}}
        self.client.acquire_token_interactive.return_value = self.result

    def test_silent_reuse_and_refresh_avoid_browser(self):
        self.client.get_accounts.return_value = [self.account]
        self.client.acquire_token_silent.return_value = self.result
        self.assertEqual(self.sign_in.acquire(), self.result)
        self.client.acquire_token_interactive.assert_not_called()
        self.client.acquire_token_silent.assert_called_once_with(self.sign_in.scopes, account=self.account)

    def test_first_login_and_silent_miss_open_browser(self):
        self.sign_in.acquire()
        self.client.acquire_token_interactive.assert_called_once_with(scopes=self.sign_in.scopes, prompt="select_account")
        self.client.acquire_token_interactive.reset_mock()
        self.client.get_accounts.return_value = [self.account]
        self.client.acquire_token_silent.return_value = None
        self.sign_in.acquire()
        self.client.acquire_token_interactive.assert_called_once_with(scopes=self.sign_in.scopes, login_hint=self.account["username"])

    def test_multiple_accounts_require_explicit_choice(self):
        self.client.get_accounts.return_value = [self.account, {"username": "other@example.test"}]
        with self.assertRaisesRegex(RuntimeError, "Multiple accounts"):
            self.sign_in.acquire()
        self.client.acquire_token_silent.assert_not_called()
        self.client.acquire_token_interactive.assert_not_called()
        self.client.get_accounts.return_value = [self.account]
        self.client.acquire_token_silent.return_value = self.result
        self.sign_in.acquire(account=self.account["username"])
        self.client.get_accounts.assert_called_with(username=self.account["username"])

    def test_forced_login_skips_silent_and_checks_account(self):
        self.client.get_accounts.return_value = [self.account]
        self.sign_in.acquire(account=self.account["username"], force_login=True)
        self.client.acquire_token_silent.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            self.sign_in.acquire(account="other@example.test", force_login=True)

    def test_errors_do_not_expose_library_payloads(self):
        self.client.get_accounts.side_effect = RuntimeError("secret-sentinel")
        with self.assertRaises(RuntimeError) as raised:
            self.sign_in.acquire()
        self.assertNotIn("sentinel", str(raised.exception))
        self.client.acquire_token_interactive.assert_not_called()

    def test_dpapi_persists_encrypts_and_sign_out_resets(self):
        kind = self.sign_in.cache.CredentialType.REFRESH_TOKEN
        entry = {"home_account_id": "synthetic", "environment": "login.microsoftonline.com",
                 "client_id": CLIENT, "secret": "refresh-sentinel", "credential_type": kind}
        self.sign_in.cache.modify(kind, entry, entry)
        raw = self.sign_in.cache_path.read_bytes()
        self.assertNotIn(b"refresh-sentinel", raw)
        reopened = DesktopSignIn(TENANT, CLIENT, API)
        self.assertEqual(list(reopened.cache.search(kind))[0]["secret"], "refresh-sentinel")
        reopened.sign_out()
        self.assertEqual(list(DesktopSignIn(TENANT, CLIENT, API).cache.search(kind)), [])
        self.assertNotIn(b"{}", self.sign_in.cache_path.read_bytes())
        self.factory.assert_not_called()  # Sign-out needs neither Microsoft nor the MCP server.

    def test_corrupt_cache_fails_closed_and_reset_recovers(self):
        self.sign_in.cache_path.write_bytes(b"not-encrypted")
        with self.assertRaises(Exception):
            list(self.sign_in.cache.search(self.sign_in.cache.CredentialType.REFRESH_TOKEN))
        self.sign_in.sign_out()
        self.assertEqual(list(DesktopSignIn(TENANT, CLIENT, API).cache.search(
            self.sign_in.cache.CredentialType.REFRESH_TOKEN)), [])

    def test_encryption_failure_has_no_plaintext_fallback(self):
        with patch("enterprise_mcp.auth.desktop_sign_in.FilePersistenceWithDataProtection", side_effect=OSError("private-sentinel")):
            with self.assertRaisesRegex(RuntimeError, "No plaintext"):
                DesktopSignIn(TENANT, CLIENT, API)

    def test_cache_is_isolated_by_tenant_client_and_api(self):
        other = "44444444-4444-4444-4444-444444444444"
        for ids in ((other, CLIENT, API), (TENANT, other, API), (TENANT, CLIENT, other)):
            self.assertNotEqual(DesktopSignIn(*ids).cache_path, self.sign_in.cache_path)
        self.assertTrue(self.sign_in.cache_path.is_relative_to(self.root))

    def test_unsupported_platform_refuses_plaintext(self):
        with patch("enterprise_mcp.auth.desktop_sign_in.sys.platform", "linux"):
            with self.assertRaisesRegex(RuntimeError, "no plaintext"):
                DesktopSignIn(TENANT, CLIENT, API)


if __name__ == "__main__":
    unittest.main()
