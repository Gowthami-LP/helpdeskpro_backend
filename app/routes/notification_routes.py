from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database

from app.core.dependencies import get_current_user, require_roles
from app.repositories.business_repository import (
    create_audit_log,
    get_user_notifications,
    retry_notification,
)

router = APIRouter(
    prefix="/api/v1/notifications",
    tags=["Notifications"],
)

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]
AdminUser = Annotated[
    dict[str, Any],
    Depends(require_roles("ADMIN")),
]


@router.get("/me")
def list_my_notifications(
    request: Request,
    current_user: CurrentUser,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> dict[str, Any]:
    """List only the authenticated user's notifications."""
    notifications = get_user_notifications(
        request.app.state.database,
        current_user["id"],
        skip=skip,
        limit=limit,
    )
    return {
        "count": len(notifications),
        "skip": skip,
        "limit": limit,
        "notifications": notifications,
    }


@router.post("/{notification_id}/retry")
def retry_failed_notification(
    notification_id: str,
    request: Request,
    current_user: AdminUser,
) -> dict[str, Any]:
    """Requeue a failed notification for the notification worker."""
    database: Database = request.app.state.database
    try:
        notification = retry_notification(database, notification_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )

    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "NOTIFICATION_REQUEUED",
            "resource_type": "notification",
            "resource_id": notification_id,
            "details": "Failed notification returned to PENDING",
        },
    )
    return {
        "message": "Notification queued for retry",
        "notification": notification,
    }
