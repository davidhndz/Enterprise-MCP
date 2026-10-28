import logging

from pathlib import Path

import jwt 

from mcp.server.auth.provider import AccessToken, TokenVerifier


class McpDevTokenVerifier(TokenVerifier):
    def __init__(self, *, public_key_path: Path, issuer: str, audience: str) -> None:
        self._public_key = (
            public_key_path.read_text()
        )
        self._issuer = issuer
        self._audience = audience

    async def verify_token(
        self,
        token: str,
    ) -> AccessToken | None:
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={
                    "require": [
                        "exp",
                        "iat",
                        "nbf",
                        "iss",
                        "aud",
                        "oid",
                        "tid",
                    ]
                },
            )

        except jwt.PyJWTError:
            return None

        scope_string = claims.get("scp", "")

        scopes = [
            scope
            for scope in scope_string.split()
            if scope
        ]

        return AccessToken(
            token=token,

            client_id=claims.get(
                "azp",
                "local-dev-client",
            ),

            scopes=scopes,

            expires_at=int(claims["exp"]),

            resource=self._audience,

            subject=claims["oid"],

            claims={
                "iss": claims["iss"],
                "oid": claims["oid"],
                "tid": claims["tid"],
                "preferred_username": claims.get(
                    "preferred_username"
                ),
            },
        )
