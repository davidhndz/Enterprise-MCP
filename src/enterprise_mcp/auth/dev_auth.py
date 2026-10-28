from datetime  import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import jwt

from enterprise_mcp.auth.identity_context import IdentityContext

DEV_ISSUER = "http://localhost/dev-auth"

DEV_RESOURCE = "http://127.0.0.1:8000/mcp"
DEV_AUDIENCE = DEV_RESOURCE

DEV_TENANT_ID = "bobrick-dev-tenant"
DEV_CLIENT_ID = "local-dev-client"

REQUIRED_SCOPE = "mcp.access"

class AuthenticationError(Exception):
    pass

class AuthorizationError(Exception):
    pass

class DevTokenIssuer:
    def __init__(self, private_key_path: Path) -> None:
        self._private_key = private_key_path.read_text()

    def issue_token(
            self,
            *,
            user_object_id: str,
            username:str,
            scopes: tuple[str,...] = (REQUIRED_SCOPE,),
            expires_minutes: int = 15,
            
    ) -> str:
        now = datetime.now(timezone.utc)

        payload = {
            "iss": DEV_ISSUER,
            "aud": DEV_AUDIENCE,

            "sub": user_object_id,
            "oid": user_object_id,
            "tid": DEV_TENANT_ID,

            "azp": DEV_CLIENT_ID,

            "preferred_username": username,

            "scp": " ".join(scopes),

            "iat": now,
            "nbf": now,
            "exp": now + timedelta(minutes=expires_minutes),

            "jti": str(uuid4()),
        }

        return jwt.encode(
            payload,
            self._private_key,
            algorithm="RS256",
        )

class DevTokenVerifier:
    def __init__(self, public_key_path: Path) -> None:
        self._public_key = public_key_path.read_text()

    def verify_token(self, token: str) -> IdentityContext:
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=["RS256"],
                audience=DEV_AUDIENCE,
                issuer=DEV_ISSUER,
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
        except jwt.PyJWTError as exc:
            raise AuthenticationError(
                "Token validation failed."
            ) from exc

        scope_string = claims.get("scp", "")

        scopes = tuple(
            scope
            for scope in scope_string.split()
            if scope
        )

        if REQUIRED_SCOPE not in scopes:
            raise AuthorizationError(
                f"Required scope '{REQUIRED_SCOPE}' is missing."
            )

        return IdentityContext(
            tenant_id=claims["tid"],
            user_object_id=claims["oid"],
            username=claims.get("preferred_username"),
            scopes=scopes,
        )