from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import DateTime, bindparam, delete, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.revoked_access_token import RevokedAccessToken
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, NotificationPreferences, RegisterRequest
from app.services.auth import (
    AccessSession,
    create_access_token,
    get_access_session,
    get_current_user,
    hash_password,
    invalid_session,
    require_registration_key,
    verify_password,
)
from app.services.auth_rate_limit import limit_auth_attempts

router = APIRouter(tags=["Authentication and settings"])
CurrentUser = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


def _profile(user: User) -> dict:
    return {"user_id": user.id, "name": user.name, "email": user.email}


def _session(user: User, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": _profile(user)}


@router.post(
    "/auth/register",
    status_code=201,
    dependencies=[Depends(limit_auth_attempts), Depends(require_registration_key)],
)
def register_user(request: RegisterRequest, db: Database):
    user = User(
        name=request.name,
        email=request.email,
        password_hash=hash_password(request.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        # The email constraint is the only uniqueness check for this insert.
        db.rollback()
        if (
            getattr(error.orig, "pgcode", None) == "23505"
            or getattr(error.orig, "sqlite_errorname", None) == "SQLITE_CONSTRAINT_UNIQUE"
        ):
            raise HTTPException(status_code=409, detail="Email is already registered") from error
        raise
    return {"message": "User registered successfully", "user": _profile(user)}


@router.post("/auth/login", dependencies=[Depends(limit_auth_attempts)])
def login_user(request: LoginRequest, response: Response, db: Database):
    user = db.query(User).filter(User.email == request.email).first()
    password_hash = user.password_hash if user else None
    if not verify_password(request.password.get_secret_value(), password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return _session(user, response)


@router.get("/auth/me")
def get_profile(user: CurrentUser):
    return _profile(user)


@router.post("/auth/logout", status_code=204)
def logout(session: Annotated[AccessSession, Depends(get_access_session)], db: Database):
    db.execute(delete(RevokedAccessToken).where(RevokedAccessToken.expires_at <= datetime.now(timezone.utc)))
    # Concurrent sign-outs of the same session both leave that session revoked.
    db.execute(
        text("""
            INSERT INTO revoked_access_tokens (id, expires_at) VALUES (:id, :expires_at)
            ON CONFLICT (id) DO NOTHING
        """).bindparams(bindparam("expires_at", type_=DateTime(timezone=True))),
        {"id": session.token_id, "expires_at": session.expires_at},
    )
    db.commit()


@router.put("/auth/change-password")
def change_password(request: ChangePasswordRequest, user: CurrentUser, response: Response, db: Database):
    version = user.token_version
    user = db.query(User).filter(User.id == user.id).populate_existing().with_for_update().one_or_none()
    if user is None or user.token_version != version:
        raise invalid_session()

    current = request.current_password.get_secret_value()
    replacement = request.new_password.get_secret_value()
    if not verify_password(current, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if current == replacement:
        raise HTTPException(status_code=422, detail="New password must differ from the current password")

    user.password_hash = hash_password(replacement)
    user.token_version += 1
    result = _session(user, response)
    db.commit()
    return {"message": "Password changed successfully", **result}


@router.get("/notifications/preferences")
def get_notification_preferences(user: CurrentUser):
    return {"flag_changes": user.flag_change_notifications}


@router.put("/notifications/preferences")
def update_notification_preferences(request: NotificationPreferences, user: CurrentUser, db: Database):
    db.execute(update(User).where(User.id == user.id).values(
        flag_change_notifications=request.flag_changes,
    ))
    db.commit()
    return {"flag_changes": request.flag_changes}
