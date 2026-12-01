from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database

from app.core.dependencies import (
    get_accessible_ticket,
    get_current_user,
    require_roles,
)
from app.repositories.business_repository import (
    create_audit_log,
    create_notification,
)
from app.repositories.ticket_repository import (
    assign_ticket,
    create_ticket,
    delete_ticket,
    get_filtered_tickets,
    get_ticket_by_id,
    get_unassigned_tickets,
    update_ticket,
    update_ticket_status,
)
from app.repositories.user_repository import get_user_by_id
from app.schemas.ticket_schema import (
    TicketAssignment,
    TicketCategory,
    TicketCreate,
    TicketPriority,
    TicketStatus,
    TicketStatusUpdate,
    TicketUpdate,
)

router = APIRouter(
    prefix="/api/v1/tickets",
    tags=["Tickets"],
)

AuthenticatedUser = Annotated[dict[str, Any], Depends(get_current_user)]
EmployeeOrAdmin = Annotated[
    dict[str, Any],
    Depends(require_roles("EMPLOYEE", "ADMIN")),
]
AdminOrTechnician = Annotated[
    dict[str, Any],
    Depends(require_roles("ADMIN", "TECHNICIAN")),
]
AdminUser = Annotated[dict[str, Any], Depends(require_roles("ADMIN"))]


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_new_ticket(
    payload: TicketCreate,
    request: Request,
    current_user: EmployeeOrAdmin,
) -> dict[str, Any]:
    """Create a ticket for the authenticated employee or administrator."""
    database: Database = request.app.state.database
    ticket_data = payload.model_dump()
    ticket_data["reported_by"] = current_user["id"]
    ticket = create_ticket(database, ticket_data)
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "TICKET_CREATED",
            "resource_type": "ticket",
            "resource_id": ticket["id"],
            "details": "A ticket was created",
        },
    )
    return {
        "message": "Ticket created successfully",
        "ticket": ticket,
    }


@router.get("/my")
def list_my_tickets(
    request: Request,
    current_user: AuthenticatedUser,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
) -> dict[str, Any]:
    """List tickets reported by the authenticated user."""
    tickets = get_filtered_tickets(
        request.app.state.database,
        status=ticket_status,
        priority=priority,
        category=category,
        reported_by=current_user["id"],
        skip=skip,
        limit=limit,
    )
    return {"count": len(tickets), "skip": skip, "limit": limit, "tickets": tickets}


@router.get("/unassigned")
def list_unassigned_tickets(
    request: Request,
    current_user: AdminOrTechnician,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> dict[str, Any]:
    """List tickets that have not been assigned to a technician."""
    tickets = get_unassigned_tickets(
        request.app.state.database,
        skip=skip,
        limit=limit,
    )
    return {"count": len(tickets), "skip": skip, "limit": limit, "tickets": tickets}


@router.get("/")
def list_tickets(
    request: Request,
    current_user: AdminOrTechnician,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
) -> dict[str, Any]:
    """Filter and paginate tickets for administrators and technicians."""
    tickets = get_filtered_tickets(
        request.app.state.database,
        status=ticket_status,
        priority=priority,
        category=category,
        skip=skip,
        limit=limit,
    )
    return {"count": len(tickets), "skip": skip, "limit": limit, "tickets": tickets}


@router.patch("/{ticket_id}/assign")
def assign_ticket_to_technician(
    ticket_id: str,
    payload: TicketAssignment,
    request: Request,
    current_user: AdminOrTechnician,
) -> dict[str, Any]:
    """Allow admins to assign any active technician and techs to self-assign."""
    database: Database = request.app.state.database
    if (
        current_user["role"] == "TECHNICIAN"
        and payload.technician_id != current_user["id"]
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Technicians can only assign tickets to themselves",
        )

    technician = get_user_by_id(database, payload.technician_id)
    if (
        technician is None
        or technician.get("role") != "TECHNICIAN"
        or not technician.get("is_active", False)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active technician not found",
        )

    previous_ticket = get_ticket_by_id(database, ticket_id)
    ticket = assign_ticket(database, ticket_id, payload.technician_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user.get("email", ""),
            "action": "TICKET_ASSIGNED",
            "resource_type": "ticket",
            "resource_id": ticket_id,
            "details": f"Assigned to technician {payload.technician_id}",
        },
    )
    if (
        previous_ticket is None
        or previous_ticket.get("assigned_to") != payload.technician_id
    ):
        create_notification(
            database,
            {
                "user_id": payload.technician_id,
                "ticket_id": ticket_id,
                "title": "Ticket assigned",
                "message": f"Ticket {ticket_id} was assigned to you",
                "type": "TICKET_ASSIGNED",
            },
        )
    return ticket


@router.patch("/{ticket_id}/status")
def change_ticket_status(
    ticket_id: str,
    payload: TicketStatusUpdate,
    request: Request,
    current_user: AdminOrTechnician,
) -> dict[str, Any]:
    """Update a ticket's status; technicians may update their own assignments."""
    database: Database = request.app.state.database
    existing_ticket = get_ticket_by_id(database, ticket_id)
    if existing_ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    if (
        current_user["role"] == "TECHNICIAN"
        and existing_ticket.get("assigned_to") != current_user["id"]
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Technicians can update only their assigned tickets",
        )

    ticket = update_ticket_status(database, ticket_id, payload.status)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "TICKET_STATUS_UPDATED",
            "resource_type": "ticket",
            "resource_id": ticket_id,
            "details": (
                f"Status changed from {existing_ticket['status']} to {ticket['status']}"
            ),
        },
    )
    reporter_id = ticket.get("reported_by")
    if reporter_id and reporter_id != current_user["id"]:
        create_notification(
            database,
            {
                "user_id": reporter_id,
                "ticket_id": ticket_id,
                "title": "Ticket status updated",
                "message": f"Ticket status changed to {ticket['status']}",
                "type": "TICKET_STATUS_UPDATED",
            },
        )
    return ticket


@router.get("/{ticket_id}")
def read_ticket(
    ticket_id: str,
    request: Request,
    current_user: AuthenticatedUser,
) -> dict[str, Any]:
    """Retrieve a ticket the authenticated user is authorized to access."""
    return get_accessible_ticket(
        request.app.state.database,
        ticket_id,
        current_user,
    )


@router.patch("/{ticket_id}")
def edit_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    request: Request,
    current_user: AuthenticatedUser,
) -> dict[str, Any]:
    """Update ticket details without changing status or assignment."""
    database: Database = request.app.state.database
    get_accessible_ticket(database, ticket_id, current_user)

    ticket = update_ticket(
        database,
        ticket_id,
        payload.model_dump(exclude_unset=True),
    )
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    if payload.model_dump(exclude_unset=True):
        create_audit_log(
            database,
            {
                "actor_id": current_user["id"],
                "actor_email": current_user["email"],
                "action": "TICKET_UPDATED",
                "resource_type": "ticket",
                "resource_id": ticket_id,
                "details": (
                    "Updated fields: "
                    + ", ".join(sorted(payload.model_dump(exclude_unset=True)))
                ),
            },
        )
    return ticket


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_ticket(
    ticket_id: str,
    request: Request,
    current_user: AdminUser,
) -> None:
    """Delete a ticket. Only administrators may perform this operation."""
    database: Database = request.app.state.database
    ticket = get_ticket_by_id(database, ticket_id)
    if ticket is None or not delete_ticket(database, ticket_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    create_audit_log(
        database,
        {
            "actor_id": current_user["id"],
            "actor_email": current_user["email"],
            "action": "TICKET_DELETED",
            "resource_type": "ticket",
            "resource_id": ticket_id,
            "details": f"Deleted ticket: {ticket.get('title', '')}",
        },
    )
