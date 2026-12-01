from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo.database import Database


def serialize_user(user: Mapping[str, Any]) -> dict[str, Any]:
    """Return user data without MongoDB internals or password hashes."""
    serialized = dict(user)
    serialized["id"] = str(serialized.pop("_id"))
    serialized.pop("hashed_password", None)
    return serialized


def create_user(
    database: Database,
    user_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Save a user and return the stored document for internal use."""
    now = datetime.now(UTC)
    document = dict(user_data)
    document["created_at"] = now
    document["updated_at"] = now
    document["is_active"] = True
    document.setdefault("role", "EMPLOYEE")

    result = database.users.insert_one(document)
    user = database.users.find_one({"_id": result.inserted_id})
    if user is None:
        raise RuntimeError("Inserted user could not be retrieved")
    return user


def get_user_by_email(
    database: Database,
    email: str,
) -> dict[str, Any] | None:
    """Retrieve a user by normalized email, including its hash internally."""
    return database.users.find_one({"email": email.lower()})


def get_user_by_id(
    database: Database,
    user_id: str,
) -> dict[str, Any] | None:
    """Retrieve a user by its MongoDB ObjectId string."""
    if not ObjectId.is_valid(user_id):
        return None
    return database.users.find_one({"_id": ObjectId(user_id)})
