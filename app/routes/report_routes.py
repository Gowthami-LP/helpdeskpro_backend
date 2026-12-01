from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database

from app.core.dependencies import require_roles
from app.repositories.business_repository import get_ticket_report
from app.schemas.ticket_schema import TicketCategory, TicketPriority, TicketStatus

router = APIRouter(
    prefix="/api/v1/reports",
    tags=["Reports"],
)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@router.get(
    "/tickets",
    dependencies=[Depends(require_roles("ADMIN"))],
)
def ticket_report(
    request: Request,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict[str, Any]:
    """Return filtered ticket data and aggregate counts; admins only."""
    start = _as_utc(date_from)
    end = _as_utc(date_to)
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be earlier than or equal to date_to",
        )

    query: dict[str, Any] = {}
    if ticket_status is not None:
        query["status"] = ticket_status
    if priority is not None:
        query["priority"] = priority
    if category is not None:
        query["category"] = category
    created_at: dict[str, datetime] = {}
    if start is not None:
        created_at["$gte"] = start
    if end is not None:
        created_at["$lte"] = end
    if created_at:
        query["created_at"] = created_at

    database: Database = request.app.state.database
    return get_ticket_report(
        database,
        query,
        skip=skip,
        limit=limit,
    )
