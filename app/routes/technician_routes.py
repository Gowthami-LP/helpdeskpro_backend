from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database

from app.core.dependencies import require_roles
from app.repositories.ticket_repository import get_tickets_for_technician
from app.repositories.user_repository import get_user_by_id

router = APIRouter(
    prefix="/api/v1/technicians",
    tags=["Technicians"],
)

AdminOrTechnician = Annotated[
    dict[str, Any],
    Depends(require_roles("ADMIN", "TECHNICIAN")),
]


@router.get("/{technician_id}/tickets")
def technician_tickets(
    technician_id: str,
    request: Request,
    current_user: AdminOrTechnician,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> dict[str, Any]:
    """Return a technician's assigned tickets to that technician or an admin."""
    database: Database = request.app.state.database
    technician = get_user_by_id(database, technician_id)
    if (
        technician is None
        or technician.get("role") != "TECHNICIAN"
        or not technician.get("is_active", False)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active technician not found",
        )

    if (
        current_user["role"] == "TECHNICIAN"
        and current_user["id"] != technician_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own assigned tickets",
        )

    tickets = get_tickets_for_technician(
        database,
        technician_id,
        skip=skip,
        limit=limit,
    )
    return {"count": len(tickets), "skip": skip, "limit": limit, "tickets": tickets}
