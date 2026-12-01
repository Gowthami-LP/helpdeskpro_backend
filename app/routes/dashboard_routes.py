from typing import Any

from fastapi import APIRouter, Depends, Request
from pymongo.database import Database

from app.core.dependencies import require_roles

router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/summary",
    dependencies=[Depends(require_roles("ADMIN"))],
)
def dashboard_summary(
    request: Request,
) -> dict[str, Any]:
    """Return high-level ticket and user metrics for administrators."""
    database: Database = request.app.state.database
    ticket_statuses = (
        "OPEN",
        "ASSIGNED",
        "IN_PROGRESS",
        "RESOLVED",
        "CLOSED",
    )
    tickets_by_status = {
        ticket_status: database.tickets.count_documents({"status": ticket_status})
        for ticket_status in ticket_statuses
    }
    return {
        "total_tickets": database.tickets.count_documents({}),
        "tickets_by_status": tickets_by_status,
        "total_users": database.users.count_documents({}),
        "active_users": database.users.count_documents({"is_active": True}),
        "technicians": database.users.count_documents(
            {"role": "TECHNICIAN", "is_active": True}
        ),
    }
