import uuid
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
)

Role = Literal["passenger", "operator", "admin"]
# Lowercased so A@x.com and a@x.com cannot become two accounts
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class UserBase(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]
    email: Email


class UserRegister(UserBase):
    password: str = Field(..., min_length=8, max_length=128)
    age: int = Field(..., ge=13, le=120)


class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    age: int | None
    role: Role


class UserLogin(BaseModel):
    email: Email
    password: str = Field(..., max_length=128)


class RoleUpdate(BaseModel):
    role: Role


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
