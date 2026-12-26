from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, SecretStr, StrictBool, StringConstraints, field_validator


Password = Annotated[SecretStr, Field(min_length=1, max_length=256)]
NewPassword = Annotated[SecretStr, Field(min_length=8, max_length=256)]


class LoginRequest(BaseModel):
    email: EmailStr
    password: Password

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        email = email.casefold()
        if len(email) > 254:
            raise ValueError("Email is too long")
        return email


class RegisterRequest(LoginRequest):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    password: NewPassword


class ChangePasswordRequest(BaseModel):
    current_password: Password
    new_password: NewPassword


class NotificationPreferences(BaseModel):
    flag_changes: StrictBool
