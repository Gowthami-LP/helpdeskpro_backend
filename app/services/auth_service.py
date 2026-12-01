from typing import Any

from pymongo.database import Database

from app.core.security import (
    create_token_pair,
    hash_password,
    verify_password,
)
from app.repositories.user_repository import (
    create_user,
    get_user_by_email,
    serialize_user,
)


class EmailAlreadyRegisteredError(ValueError):
    """Raised when a registration email is already in use."""


class AdminLoginRequiredError(PermissionError):
    """Raised when an administrator uses the regular login endpoint."""


def register_user(
    database: Database,
    user_data: dict[str, Any],
) -> dict[str, Any]:
    """Register a new employee account."""
    email = str(user_data["email"]).lower()
    if get_user_by_email(database, email) is not None:
        raise EmailAlreadyRegisteredError("Email is already registered")

    new_user = dict(user_data)
    password = new_user.pop("password")
    new_user["email"] = email
    new_user["hashed_password"] = hash_password(password)
    new_user["role"] = "EMPLOYEE"

    return serialize_user(create_user(database, new_user))


def authenticate_user(
    database: Database,
    email: str,
    password: str,
) -> dict[str, Any] | None:
    """Return an active user when the email and password are valid."""
    user = get_user_by_email(database, email.lower())
    if user is None or not verify_password(
        password,
        user["hashed_password"],
    ):
        return None
    if not user.get("is_active", False):
        return None
    return user


def login_user(
    database: Database,
    email: str,
    password: str,
) -> dict[str, Any] | None:
    """Authenticate a user and return their tokens and public profile."""
    user = authenticate_user(database, email, password)
    if user is None:
        return None
    if user["role"] == "ADMIN":
        raise AdminLoginRequiredError("Use the administrator login endpoint")

    return _login_response(user)


def login_admin_user(
    database: Database,
    email: str,
    password: str,
) -> dict[str, Any] | None:
    """Authenticate an administrator without allowing other roles."""
    user = authenticate_user(database, email, password)
    if user is None:
        return None
    if user["role"] != "ADMIN":
        raise PermissionError("Administrator access required")
    return _login_response(user)


def _login_response(user: dict[str, Any]) -> dict[str, Any]:
    """Build the public login response for an authenticated user."""
    return {
        **create_token_pair(str(user["_id"]), user["role"]),
        "user": serialize_user(user),
    }
