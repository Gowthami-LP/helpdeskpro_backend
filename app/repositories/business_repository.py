from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from app.repositories.user_repository import serialize_user


def valid_object_id(value: str) -> bool:
    return ObjectId.is_valid(value)


def to_object_id(value: str) -> ObjectId:
    if not valid_object_id(value):
        raise ValueError("Invalid MongoDB ObjectId")
    return ObjectId(value)


def utc_now() -> datetime:
    return datetime.now(UTC)


def serialize_document(document: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a MongoDB document to API data without exposing password hashes."""
    serialized: dict[str, Any] = {}
    for key, value in document.items():
        if key == "hashed_password":
            continue
        if key == "_id":
            serialized["id"] = str(value)
        else:
            serialized[key] = value
    return serialized


def create_comment(
    database: Database,
    comment_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Insert a ticket comment and return its serialized representation."""
    document = dict(comment_data)
    document["created_at"] = utc_now()
    result = database.comments.insert_one(document)
    document["_id"] = result.inserted_id
    return serialize_document(document)


def get_ticket_comments(
    database: Database,
    ticket_id: str,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return comments for a ticket in chronological order."""
    if not valid_object_id(ticket_id):
        return []
    comments = (
        database.comments.find({"ticket_id": ticket_id})
        .sort("created_at", 1)
        .skip(skip)
        .limit(limit)
    )
    return [serialize_document(comment) for comment in comments]


def create_managed_user(
    database: Database,
    user_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Create an admin-managed user without returning the password hash."""
    now = utc_now()
    document = dict(user_data)
    document["created_at"] = now
    document["updated_at"] = now
    document["is_active"] = True
    result = database.users.insert_one(document)
    safe_user = {
        key: value for key, value in document.items() if key != "hashed_password"
    }
    safe_user["id"] = str(result.inserted_id)
    return safe_user


def get_all_users(
    database: Database,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return users without password hashes."""
    users = database.users.find().sort("created_at", DESCENDING).skip(skip).limit(limit)
    return [serialize_user(user) for user in users]


def get_user(database: Database, user_id: str) -> dict[str, Any] | None:
    """Retrieve a user by ID without exposing its password hash."""
    if not valid_object_id(user_id):
        return None
    user = database.users.find_one({"_id": to_object_id(user_id)})
    if user is None:
        return None
    return serialize_user(user)


def update_managed_user(
    database: Database,
    user_id: str,
    update_data: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Update an admin-managed user's permitted profile fields."""
    if not valid_object_id(user_id):
        return None
    if not update_data:
        return get_user(database, user_id)

    allowed_fields = {"full_name", "department", "role"}
    if not set(update_data).issubset(allowed_fields):
        raise ValueError("Unsupported user fields")

    updates = dict(update_data)
    updates["updated_at"] = utc_now()
    result = database.users.update_one(
        {"_id": to_object_id(user_id)},
        {"$set": updates},
    )
    if result.matched_count == 0:
        return None
    return get_user(database, user_id)


def deactivate_user(database: Database, user_id: str) -> dict[str, Any] | None:
    """Deactivate a user while preserving their records."""
    if not valid_object_id(user_id):
        return None

    result = database.users.update_one(
        {"_id": to_object_id(user_id)},
        {"$set": {"is_active": False, "updated_at": utc_now()}},
    )
    if result.matched_count == 0:
        return None
    return get_user(database, user_id)


def create_notification(
    database: Database,
    notification_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Create a pending in-app notification."""
    now = utc_now()
    document = dict(notification_data)
    document.setdefault("status", "PENDING")
    document.setdefault("attempts", 0)
    document["created_at"] = now
    document["updated_at"] = now
    result = database.notifications.insert_one(document)
    document["_id"] = result.inserted_id
    return serialize_document(document)


def get_user_notifications(
    database: Database,
    user_id: str,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return a user's notifications, newest first."""
    notifications = (
        database.notifications.find({"user_id": user_id})
        .sort("created_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )
    return [serialize_document(item) for item in notifications]


def retry_notification(
    database: Database,
    notification_id: str,
) -> dict[str, Any] | None:
    """Move a failed notification back to PENDING for a future worker."""
    if not valid_object_id(notification_id):
        return None
    notification = database.notifications.find_one(
        {"_id": to_object_id(notification_id)}
    )
    if notification is None:
        return None
    if notification.get("status") != "FAILED":
        raise ValueError("Only failed notifications can be retried")

    result = database.notifications.update_one(
        {"_id": to_object_id(notification_id), "status": "FAILED"},
        {
            "$set": {
                "status": "PENDING",
                "updated_at": utc_now(),
            }
        },
    )
    if result.matched_count == 0:
        raise ValueError("Notification is no longer in FAILED status")
    updated = database.notifications.find_one({"_id": to_object_id(notification_id)})
    if updated is None:
        return None
    return serialize_document(updated)


def create_audit_log(
    database: Database,
    audit_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Append an audit record."""
    document = dict(audit_data)
    document["created_at"] = utc_now()
    result = database.audit_logs.insert_one(document)
    document["_id"] = result.inserted_id
    return serialize_document(document)


def get_audit_logs(
    database: Database,
    skip: int = 0,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return audit logs newest first."""
    logs = (
        database.audit_logs.find()
        .sort("created_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )
    return [serialize_document(log) for log in logs]


def get_ticket_report(
    database: Database,
    query: Mapping[str, Any],
    *,
    skip: int,
    limit: int,
) -> dict[str, Any]:
    """Return paginated tickets and aggregate counts for the same filters."""
    filter_query = dict(query)
    tickets = (
        database.tickets.find(filter_query)
        .sort("created_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )
    report: dict[str, Any] = {
        "total": database.tickets.count_documents(filter_query),
        "skip": skip,
        "limit": limit,
        "tickets": [serialize_document(ticket) for ticket in tickets],
    }
    for field in ("status", "priority", "category"):
        groups = database.tickets.aggregate(
            [
                {"$match": filter_query},
                {
                    "$group": {
                        "_id": f"${field}",
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
        report[f"tickets_by_{field}"] = {
            group["_id"]: group["count"] for group in groups if group["_id"] is not None
        }
    return report
