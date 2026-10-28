from dataclasses import dataclass

@dataclass(frozen=True)
class IdentityContext:
    tenant_id: str
    user_object_id: str
    username: str | None
    scopes: tuple[str, ...]

