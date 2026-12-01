from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings


def create_mongo_client() -> MongoClient:
    """Create a MongoDB client and verify that the server is reachable."""
    client = MongoClient(
        settings.MONGODB_URL,
        serverSelectionTimeoutMS=5000,
    )
    try:
        client.admin.command("ping")
    except PyMongoError:
        client.close()
        raise
    return client


def get_database(client: MongoClient) -> Database:
    """Return the configured HelpDeskPro database."""
    return client[settings.DATABASE_NAME]


def create_indexes(database: Database) -> None:
    """Create indexes used by user, ticket, comment, notification, and audit queries."""
    database.users.create_index("email", unique=True)
    database.tickets.create_index("status")
    database.tickets.create_index("priority")
    database.tickets.create_index("created_at")
    database.tickets.create_index("reported_by")
    database.tickets.create_index("assigned_to")
    database.tickets.create_index(
        [("status", 1), ("created_at", -1)],
    )
    database.comments.create_index(
        [("ticket_id", 1), ("created_at", 1)],
    )
    database.notifications.create_index(
        [("user_id", 1), ("created_at", -1)],
    )
    database.notifications.create_index(
        [("status", 1), ("created_at", 1)],
    )
    database.audit_logs.create_index(
        [("actor_id", 1), ("created_at", -1)],
    )
    database.audit_logs.create_index(
        [("resource_type", 1), ("resource_id", 1)],
    )
    database.audit_logs.create_index([("created_at", -1)])
