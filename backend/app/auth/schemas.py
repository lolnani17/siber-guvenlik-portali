from pydantic import BaseModel, ConfigDict


class CurrentUser(BaseModel):
    model_config = ConfigDict(frozen=True)

    sub: str
    username: str | None = None
    roles: frozenset[str] = frozenset()
