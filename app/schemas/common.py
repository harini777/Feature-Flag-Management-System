from typing import Annotated

from pydantic import AfterValidator


def validate_cache_key_part(value: str) -> str:
    if not value.strip() or ":" in value:
        raise ValueError("Must be nonblank and cannot contain a colon")
    return value


CacheKeyPart = Annotated[str, AfterValidator(validate_cache_key_part)]
