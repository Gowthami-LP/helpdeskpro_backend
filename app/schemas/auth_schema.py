from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

UserRole = Literal["EMPLOYEE", "TECHNICIAN", "ADMIN"]


class AuthBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserRegister(AuthBase):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    department: str = Field(min_length=2, max_length=100)


class UserLogin(AuthBase):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AdminLogin(UserLogin):
    """Credentials for the administrator-only login endpoint."""


class RefreshTokenRequest(AuthBase):
    refresh_token: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    department: str
    role: UserRole
    is_active: bool
