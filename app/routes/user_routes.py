from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.dependencies import require_roles
from app.core.security import hash_password
from app.repositories.business_repository import (
    create_audit_log,
    create_managed_user,
    deactivate_user,
    get_all_users,
    get_user,
    update_managed_user,
)
from app.schemas.business_schema import UserCreate, UserUpdate

router = APIRouter(
    prefix="/api/v1/users",
    tags=["User Management"],
)

AdminUser = Annotated[
    dict[str, Any],
    Depends(require_roles("ADMIN")),
]


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_managed_user_route(
    payload: UserCreate,
    request: Request,
    current_user: AdminUser,
) -> dict[str, Any]:
    """Create an employee, technician, or administrator; admins only."""
    database: Database = request.app.state.database
    user_data = payload.model_dump()
    user_data["email"] = str(payload.email).lower()
    password = user_data.pop("password")
    user_data["hashed_password"] = hash_password(password)
    try:
        user = create_managed_user(database, user_data)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from exc

    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "USER_CREATED",
            "resource_type": "user",
            "resource_id": user["id"],
            "details": f"Created a {user['role']} account",
        },
    )
    return {"message": "User created successfully", "user": user}


@router.get("/", dependencies=[Depends(require_roles("ADMIN"))])
def list_users(
    request: Request,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> dict[str, Any]:
    """List users without exposing password hashes; admins only."""
    users = get_all_users(
        request.app.state.database,
        skip=skip,
        limit=limit,
    )
    return {"count": len(users), "skip": skip, "limit": limit, "users": users}


@router.get(
    "/{user_id}",
    dependencies=[Depends(require_roles("ADMIN"))],
)
def get_managed_user(
    user_id: str,
    request: Request,
) -> dict[str, Any]:
    """Retrieve a user profile; admins only."""
    user = get_user(request.app.state.database, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@router.patch("/{user_id}")
def update_managed_user_route(
    user_id: str,
    payload: UserUpdate,
    request: Request,
    current_user: AdminUser,
) -> dict[str, Any]:
    """Update permitted user profile fields; admins only."""
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one user field must be provided",
        )

    database: Database = request.app.state.database
    user = update_managed_user(database, user_id, updates)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "USER_UPDATED",
            "resource_type": "user",
            "resource_id": user_id,
            "details": f"Updated fields: {', '.join(sorted(updates))}",
        },
    )
    return {"message": "User updated successfully", "user": user}


@router.patch("/{user_id}/deactivate")
def deactivate_managed_user(
    user_id: str,
    request: Request,
    current_user: AdminUser,
) -> dict[str, Any]:
    """Deactivate a user without deleting their history; admins only."""
    database: Database = request.app.state.database
    user = deactivate_user(database, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "USER_DEACTIVATED",
            "resource_type": "user",
            "resource_id": user_id,
            "details": "User account was deactivated",
        },
    )
    return {"message": "User deactivated successfully", "user": user}
