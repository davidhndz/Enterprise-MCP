import asyncio
import logging

from uuid import UUID

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError

from mcp.server.auth.provider import AccessToken, TokenVerifier

logger = logging.getLogger(__name__)

class EntraTokenVerifier(TokenVerifier):
    """
    Validates Microsoft Entra ID v2.0 access tokens
    issued for the enterprise MCP API.

    This verifier accepts tokens from exactly one tenant.
    It does not acquire or exchange tokens.
    """

    def __init__(self, *, tenant_id: str, audience: str) -> None:
        self._tenant_id = str(UUID(tenant_id))

        if not audience:
            raise ValueError("Entra audience cannot be empty.")

        self._audience = audience

        self._issuer = (
            "https://login.microsoftonline.com/"
            f"{self._tenant_id}/v2.0")

        self._jwks_url = (
            "https://login.microsoftonline.com/"
            f"{self._tenant_id}/discovery/v2.0/keys"
        )

        self._jwks_client = PyJWKClient(
            self._jwks_url,
            cache_jwk_set=True,
            lifespan=3600,
            cache_keys=True,
            timeout=5,
        )

    async def verify_token(
        self,
        token: str,
    ) -> AccessToken | None:
        """
        Return a validated MCP access token, or None.

        Invalid tokens never produce an authenticated
        identity.
        """

        try:
            # PyJWKClient uses synchronous network I/O.
            # Run key retrieval off the async event loop.
            signing_key = await asyncio.to_thread(
                self._jwks_client.get_signing_key_from_jwt,
                token,
            )

            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=30,
                options={
                    "require": [
                        "exp",
                        "iat",
                        "nbf",
                        "iss",
                        "aud",
                        "tid",
                        "oid",
                        "ver",
                        "azp",
                        "scp",
                    ]
                },
            )

            # This implementation only accepts Entra v2.
            if claims["ver"] != "2.0":
                return None

            # Verify tenant and employee object ID.
            if str(UUID(claims["tid"])) != self._tenant_id:
                return None

            user_object_id = str(UUID(claims["oid"]))

            if not isinstance(claims["azp"], str):
                return None

            if not claims["azp"]:
                return None

            if not isinstance(claims["scp"], str):
                return None

            scopes = claims["scp"].split()

            if not scopes:
                return None

            return AccessToken(
                token=token,
                client_id=claims["azp"],
                scopes=scopes,
                expires_at=int(claims["exp"]),
                resource=self._audience,
                subject=user_object_id,
                claims={
                    "iss": claims["iss"],
                    "oid": user_object_id,
                    "tid": self._tenant_id,
                    "azp": claims["azp"],
                    "preferred_username": claims.get(
                        "preferred_username"
                    ),
                },
            )

        except (
            jwt.PyJWTError,
            PyJWKClientError,
            ValueError,
            TypeError,
            OSError,
        ) as exc:
            logger.warning(
                "Entra access token validation failed (%s)",
                type(exc).__name__,
            )
            return None
