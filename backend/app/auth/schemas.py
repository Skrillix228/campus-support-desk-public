from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints
from pydantic import field_validator
from pydantic_core import PydanticCustomError

from app.db.models import UserRole

Username = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,63}$")]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=64)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class RegisterRequest(LoginRequest):
    username: Username
    email: Annotated[EmailStr, Field(max_length=254)]

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if len(password) < 12:
            raise PydanticCustomError("password_min_length", "Use at least 12 characters.")
        if not any(char.isupper() for char in password):
            raise PydanticCustomError("password_uppercase", "Include an uppercase letter.")
        if not any(char.islower() for char in password):
            raise PydanticCustomError("password_lowercase", "Include a lowercase letter.")
        if not any(char.isdigit() for char in password):
            raise PydanticCustomError("password_digit", "Include a digit.")
        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
