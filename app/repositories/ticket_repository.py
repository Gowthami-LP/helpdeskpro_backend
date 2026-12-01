from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from app.schemas.ticket_schema import TicketCategory, TicketPriority, TicketStatus


def serialize_ticket(ticket: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a MongoDB ticket document to a JSON-friendly mapping."""
    return {
        "id": str(ticket["_id"]),
        **{key: value for key, value in ticket.items() if key != "_id"},
    }


def create_ticket(
    database: Database,
    ticket_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Insert a ticket and return its serialized representation."""
    now = datetime.now(UTC)
    document = dict(ticket_data)
    document.setdefault("status", "OPEN")
    document.setdefault("assigned_to", None)
    document["created_at"] = now
    document["updated_at"] = now

    result = database.tickets.insert_one(document)
    document["_id"] = result.inserted_id
    return serialize_ticket(document)


def get_all_tickets(database: Database) -> list[dict[str, Any]]:
    """Return the latest 100 tickets."""
    return get_filtered_tickets(database)


def get_filtered_tickets(
    database: Database,
    *,
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    reported_by: str | None = None,
    assigned_to: str | None = None,
    unassigned: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Filter and paginate tickets, newest first."""
    query: dict[str, Any] = {}
    if status is not None:
        query["status"] = status
    if priority is not None:
        query["priority"] = priority
    if category is not None:
        query["category"] = category
    if reported_by is not None:
        query["reported_by"] = reported_by
    if assigned_to is not None:
        query["assigned_to"] = assigned_to
    if unassigned:
        query["assigned_to"] = None

    tickets = (
        database.tickets.find(query)
        .sort("created_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )
    return [serialize_ticket(ticket) for ticket in tickets]


def get_tickets_for_technician(
    database: Database,
    technician_id: str,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return a technician's assigned tickets, newest first."""
    return get_filtered_tickets(
        database,
        assigned_to=technician_id,
        skip=skip,
        limit=limit,
    )


def get_unassigned_tickets(
    database: Database,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return tickets without an assigned technician."""
    return get_filtered_tickets(
        database,
        unassigned=True,
        skip=skip,
        limit=limit,
    )


def get_ticket_by_id(
    database: Database,
    ticket_id: str,
) -> dict[str, Any] | None:
    """Retrieve a ticket by its MongoDB ObjectId string."""
    if not ObjectId.is_valid(ticket_id):
        return None

    ticket = database.tickets.find_one({"_id": ObjectId(ticket_id)})
    if ticket is None:
        return None
    return serialize_ticket(ticket)


def update_ticket(
    database: Database,
    ticket_id: str,
    update_data: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Update a ticket and return its new representation."""
    if not ObjectId.is_valid(ticket_id):
        return None
    if not update_data:
        return get_ticket_by_id(database, ticket_id)

    allowed_fields = {"title", "description", "category", "priority"}
    if not set(update_data).issubset(allowed_fields):
        raise ValueError("Only ticket detail fields may be updated")

    updates = dict(update_data)
    updates["updated_at"] = datetime.now(UTC)
    database.tickets.update_one(
        {"_id": ObjectId(ticket_id)},
        {"$set": updates},
    )
    return get_ticket_by_id(database, ticket_id)


def update_ticket_status(
    database: Database,
    ticket_id: str,
    status: TicketStatus,
) -> dict[str, Any] | None:
    """Update a ticket's status independently from its details."""
    if not ObjectId.is_valid(ticket_id):
        return None

    result = database.tickets.update_one(
        {"_id": ObjectId(ticket_id)},
        {
            "$set": {
                "status": status,
                "updated_at": datetime.now(UTC),
            }
        },
    )
    if result.matched_count == 0:
        return None
    return get_ticket_by_id(database, ticket_id)


def assign_ticket(
    database: Database,
    ticket_id: str,
    technician_id: str,
) -> dict[str, Any] | None:
    """Assign a ticket to a verified technician's ID."""
    if not ObjectId.is_valid(ticket_id) or not ObjectId.is_valid(technician_id):
        return None

    result = database.tickets.update_one(
        {"_id": ObjectId(ticket_id)},
        {
            "$set": {
                "assigned_to": technician_id,
                "status": "ASSIGNED",
                "updated_at": datetime.now(UTC),
            }
        },
    )
    if result.matched_count == 0:
        return None
    return get_ticket_by_id(database, ticket_id)


def delete_ticket(database: Database, ticket_id: str) -> bool:
    """Delete a ticket by its MongoDB ObjectId string."""
    if not ObjectId.is_valid(ticket_id):
        return False

    result = database.tickets.delete_one({"_id": ObjectId(ticket_id)})
    return result.deleted_count == 1
