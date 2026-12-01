from collections.abc import Callable
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.core.security import decode_token
from app.repositories.ticket_repository import get_ticket_by_id
from app.repositories.user_repository import get_user_by_id, serialize_user

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> dict[str, Any]:
    """Validate an access token and load the active user from MongoDB."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized

    try:
        payload = decode_token(credentials.credentials)
    except jwt.InvalidTokenError as exc:
        raise unauthorized from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not isinstance(user_id, str):
        raise unauthorized

    user = get_user_by_id(request.app.state.database, user_id)
    if user is None or not user.get("is_active", False):
        raise unauthorized
    return serialize_user(user)


def get_accessible_ticket(
    database: Database,
    ticket_id: str,
    current_user: dict[str, Any],
) -> dict[str, Any]:
    """Load a ticket only when the current user is allowed to access it."""
    ticket = get_ticket_by_id(database, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )

    role = current_user["role"]
    if role == "ADMIN":
        return ticket
    if role == "EMPLOYEE" and ticket.get("reported_by") == current_user["id"]:
        return ticket
    if role == "TECHNICIAN" and ticket.get("assigned_to") == current_user["id"]:
        return ticket
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have access to this ticket",
    )


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    """Create a dependency that checks roles from the loaded user record."""
    if not allowed_roles:
        raise ValueError("At least one role must be specified")

    def role_checker(
        current_user: Annotated[
            dict[str, Any],
            Depends(get_current_user),
        ],
    ) -> dict[str, Any]:
        if current_user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return role_checker
