"""Offline OBO tests. No Entra, Graph, real credentials, or environment changes."""

import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from mcp.server.auth.provider import AccessToken

from enterprise_mcp.auth.graph_obo import GraphAccessError, GraphOboClient, GraphOboConfig


class GraphOboTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.config = GraphOboConfig("tenant", "api", "secret-sentinel")
        self.client = GraphOboClient(self.config, "mcp.access")
        self.caller = AccessToken(
            token="incoming-mcp-sentinel", client_id="local-client", resource="api",
            scopes=["mcp.access"], claims={"tid": "tenant", "oid": "employee-a"},
        )
        self.app_patch = patch("enterprise_mcp.auth.graph_obo.msal.ConfidentialClientApplication")
        self.app_factory = self.app_patch.start()
        self.addCleanup(self.app_patch.stop)
        self.app = self.app_factory.return_value
        self.app.acquire_token_on_behalf_of.return_value = {"access_token": "graph-sentinel"}
        self.http_patch = patch("enterprise_mcp.auth.graph_obo.urlopen")
        self.http = self.http_patch.start()
        self.addCleanup(self.http_patch.stop)
        self.set_profile("employee-a")

    def set_profile(self, employee):
        self.http.return_value.__enter__.return_value = io.BytesIO(json.dumps({
            "id": employee, "displayName": "Employee", "userPrincipalName": "employee@example.test"
        }).encode())

    async def test_exchange_uses_incoming_assertion_and_graph_token_only_downstream(self):
        result = await self.client.get_profile(self.caller)
        self.app.acquire_token_on_behalf_of.assert_called_once_with(
            user_assertion="incoming-mcp-sentinel", scopes=["https://graph.microsoft.com/User.Read"]
        )
        request = self.http.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer graph-sentinel")
        self.assertEqual(result["graph_user_id"], "employee-a")
        self.assertNotIn("sentinel", json.dumps(result))
        self.assertNotIn("secret-sentinel", repr(self.config))

    async def test_invalid_caller_never_exchanges(self):
        for changes in ({"scopes": []}, {"claims": {"tid": "other", "oid": "employee-a"}},
                        {"claims": {"tid": "tenant"}}, {"resource": "graph"}):
            with self.subTest(changes=changes):
                with self.assertRaises(GraphAccessError):
                    await self.client.get_profile(self.caller.model_copy(update=changes))
        self.app_factory.assert_not_called()
        self.http.assert_not_called()

    async def test_failed_exchange_is_sanitized_and_does_not_call_graph(self):
        for response in (
            {"error": "invalid_client", "error_description": "secret-sentinel"},
            {"error": "invalid_grant", "error_codes": [65001], "error_description": "incoming-mcp-sentinel"},
            {"error": "invalid_grant", "claims": "private-sentinel"},
        ):
            self.app.acquire_token_on_behalf_of.return_value = response
            with self.assertRaises(GraphAccessError) as raised:
                await self.client.get_profile(self.caller)
            self.assertNotIn("sentinel", str(raised.exception))
        self.http.assert_not_called()

    async def test_network_exception_is_sanitized(self):
        self.app.acquire_token_on_behalf_of.side_effect = RuntimeError("secret-sentinel")
        with self.assertRaises(GraphAccessError) as raised:
            await self.client.get_profile(self.caller)
        self.assertNotIn("sentinel", str(raised.exception))
        self.http.assert_not_called()

    async def test_graph_failure_does_not_expose_response(self):
        self.http.side_effect = HTTPError("https://graph.microsoft.com", 403, "private-sentinel", {}, None)
        with self.assertRaisesRegex(GraphAccessError, "HTTP 403") as raised:
            await self.client.get_profile(self.caller)
        self.assertNotIn("sentinel", str(raised.exception))

    async def test_two_users_use_separate_assertions_and_caches(self):
        await self.client.get_profile(self.caller)
        self.set_profile("employee-b")
        second = self.caller.model_copy(update={
            "token": "second-mcp-sentinel", "claims": {"tid": "tenant", "oid": "employee-b"}
        })
        result = await self.client.get_profile(second)
        self.assertEqual(result["graph_user_id"], "employee-b")
        self.assertEqual(self.app_factory.call_count, 2)
        self.assertEqual(self.app.acquire_token_on_behalf_of.call_args.kwargs["user_assertion"], "second-mcp-sentinel")

    async def test_wrong_graph_employee_fails_closed(self):
        self.set_profile("another-employee")
        with self.assertRaisesRegex(GraphAccessError, "does not match"):
            await self.client.get_profile(self.caller)


if __name__ == "__main__":
    unittest.main()
