from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class BusinessBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommentCreate(BusinessBase):
    message: str = Field(min_length=2, max_length=2000)


class UserCreate(BusinessBase):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    department: str = Field(min_length=2, max_length=100)
    role: Literal["EMPLOYEE", "TECHNICIAN", "ADMIN"]


class UserUpdate(BusinessBase):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    department: str | None = Field(default=None, min_length=2, max_length=100)
    role: Literal["EMPLOYEE", "TECHNICIAN", "ADMIN"] | None = None
