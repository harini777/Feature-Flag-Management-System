from pydantic import BaseModel

from app.schemas.common import CacheKeyPart


class EnvironmentCreate(BaseModel):
    name: CacheKeyPart
    description: str


class EnvironmentUpdate(BaseModel):
    name: CacheKeyPart
    description: str
