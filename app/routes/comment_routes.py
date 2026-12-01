from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from pymongo.database import Database

from app.core.dependencies import get_accessible_ticket, get_current_user
from app.repositories.business_repository import (
    create_audit_log,
    create_comment,
    create_notification,
    get_ticket_comments,
)
from app.schemas.business_schema import CommentCreate

router = APIRouter(
    prefix="/api/v1/tickets",
    tags=["Comments"],
)

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


@router.get("/{ticket_id}/comments")
def list_comments(
    ticket_id: str,
    request: Request,
    current_user: CurrentUser,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> dict[str, Any]:
    """List comments when the user can access the parent ticket."""
    database: Database = request.app.state.database
    get_accessible_ticket(database, ticket_id, current_user)
    comments = get_ticket_comments(
        database,
        ticket_id,
        skip=skip,
        limit=limit,
    )
    return {
        "count": len(comments),
        "skip": skip,
        "limit": limit,
        "comments": comments,
    }


@router.post(
    "/{ticket_id}/comments",
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    ticket_id: str,
    payload: CommentCreate,
    request: Request,
    current_user: CurrentUser,
) -> dict[str, Any]:
    """Add a comment and notify the other participant on the ticket."""
    database: Database = request.app.state.database
    ticket = get_accessible_ticket(database, ticket_id, current_user)
    comment = create_comment(
        database,
        {
            "ticket_id": ticket_id,
            "user_id": current_user["id"],
            "user_name": current_user["full_name"],
            "message": payload.message,
        },
    )
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "COMMENT_CREATED",
            "resource_type": "ticket",
            "resource_id": ticket_id,
            "details": "A ticket comment was added",
        },
    )

    reporter_id = ticket.get("reported_by")
    assigned_id = ticket.get("assigned_to")
    recipient_id = assigned_id if reporter_id == current_user["id"] else reporter_id
    if recipient_id and recipient_id != current_user["id"]:
        create_notification(
            database,
            {
                "user_id": recipient_id,
                "ticket_id": ticket_id,
                "title": "New ticket comment",
                "message": (f"{current_user['full_name']} commented on a ticket"),
                "type": "COMMENT",
            },
        )

    return {
        "message": "Comment added successfully",
        "comment": comment,
    }
