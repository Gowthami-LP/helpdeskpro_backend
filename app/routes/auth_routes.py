from typing import Annotated, Any

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.dependencies import get_current_user
from app.core.security import create_token_pair, decode_token
from app.repositories.user_repository import get_user_by_id
from app.schemas.auth_schema import (
    AdminLogin,
    RefreshTokenRequest,
    UserLogin,
    UserRegister,
    UserResponse,
)
from app.services.auth_service import (
    AdminLoginRequiredError,
    EmailAlreadyRegisteredError,
    login_admin_user,
    login_user,
    register_user,
)

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
)
def register(payload: UserRegister, request: Request) -> dict:
    """Register a new employee account."""
    database: Database = request.app.state.database
    try:
        return register_user(database, payload.model_dump())
    except (EmailAlreadyRegisteredError, DuplicateKeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from exc


@router.post("/login")
def login(payload: UserLogin, request: Request) -> dict:
    """Authenticate a user and issue access and refresh tokens."""
    database: Database = request.app.state.database
    try:
        result = login_user(database, str(payload.email), payload.password)
    except AdminLoginRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Use /api/v1/auth/admin/login for administrator accounts",
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result


@router.post("/admin/login")
def admin_login(payload: AdminLogin, request: Request) -> dict:
    """Authenticate an administrator through the dedicated admin endpoint."""
    database: Database = request.app.state.database
    try:
        result = login_admin_user(
            database,
            str(payload.email),
            payload.password,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result


@router.post("/refresh")
def refresh_tokens(
    payload: RefreshTokenRequest,
    request: Request,
) -> dict[str, str]:
    """Issue a new token pair from a valid refresh token."""
    try:
        claims = decode_token(payload.refresh_token)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = claims.get("sub")
    if claims.get("type") != "refresh" or not isinstance(user_id, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    database: Database = request.app.state.database
    user = get_user_by_id(database, user_id)
    if user is None or not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User is unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return create_token_pair(user_id, user["role"])


@router.get("/me", response_model=UserResponse)
def get_profile(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    """Return the authenticated user's public profile."""
    return current_user
