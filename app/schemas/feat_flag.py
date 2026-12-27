from typing import Literal

from pydantic import BaseModel, field_validator

from app.schemas.common import CacheKeyPart


class FlagCreate(BaseModel):
    environment_id: int
    key: CacheKeyPart
    type: Literal["boolean"]
    default_value: str | None = None
    enabled: bool = False
    description: str | None = None
    owner_team: str | None = None


class FlagUpdate(BaseModel):
    key: CacheKeyPart | None = None
    type: Literal["boolean"] | None = None
    default_value: str | None = None
    enabled: bool | None = None
    description: str | None = None
    owner_team: str | None = None

    @field_validator("key", "type", "enabled", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Cannot be null")
        return value
