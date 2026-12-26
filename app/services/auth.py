import os
from datetime import datetime, timedelta, timezone
from secrets import compare_digest, token_urlsafe
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User

_PASSWORD_HASHER = PasswordHasher()
_DUMMY_HASH = _PASSWORD_HASHER.hash(token_urlsafe())
_ISSUER = "featureflow"
_AUDIENCE = "featureflow-admin"
_ALGORITHM = "HS256"
_TOKEN_LIFETIME = timedelta(hours=1)

bearer_scheme = HTTPBearer(auto_error=False)
evaluation_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)
registration_key_scheme = APIKeyHeader(name="X-Registration-Key", auto_error=False)


def hash_password(password: str) -> str:
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _PASSWORD_HASHER.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="JWT authentication is not configured")
    return secret


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user.id),
            "iss": _ISSUER,
            "aud": _AUDIENCE,
            "iat": now,
            "exp": now + _TOKEN_LIFETIME,
            "ver": user.token_version,
        },
        _jwt_secret(),
        algorithm=_ALGORITHM,
    )


def invalid_session() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise invalid_session()

    secret = _jwt_secret()
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=[_ALGORITHM],
            issuer=_ISSUER,
            audience=_AUDIENCE,
            options={"require": ["sub", "iss", "aud", "iat", "exp", "ver"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id <= 2_147_483_647 or type(claims["ver"]) is not int:
            raise ValueError("Invalid account claims")
    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise invalid_session() from error

    user = db.get(User, user_id)
    if user is None or user.token_version != claims["ver"]:
        raise invalid_session()
    return user


def get_current_actor(user: Annotated[User, Depends(get_current_user)]) -> str:
    return user.email


def _verify_key(config_name: str, supplied: str | None, purpose: str):
    expected = os.getenv(config_name)
    if not expected:
        raise HTTPException(status_code=503, detail=f"{purpose} is not configured")
    if supplied is None or not compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail=f"Missing or invalid {purpose.lower()} key")


def require_evaluation_key(key: Annotated[str | None, Security(evaluation_key_scheme)]):
    _verify_key("EVALUATION_API_KEY", key, "Flag evaluation")


def require_registration_key(key: Annotated[str | None, Security(registration_key_scheme)]):
    _verify_key("REGISTRATION_KEY", key, "Account registration")
