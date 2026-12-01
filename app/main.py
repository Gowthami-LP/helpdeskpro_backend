import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.database.connection import (
    create_indexes,
    create_mongo_client,
    get_database,
)
from app.routes.audit_routes import router as audit_router
from app.routes.auth_routes import router as auth_router
from app.routes.comment_routes import router as comment_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.notification_routes import router as notification_router
from app.routes.report_routes import router as report_router
from app.routes.technician_routes import router as technician_router
from app.routes.ticket_routes import router as ticket_router
from app.routes.user_routes import router as user_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared MongoDB resources at startup and close them at shutdown."""
    client: MongoClient | None = None
    try:
        client = create_mongo_client()
        database = get_database(client)
        create_indexes(database)
        app.state.mongo_client = client
        app.state.database = database
        logger.info("MongoDB connected; HelpDeskPro application started")
        yield
    finally:
        if client is not None:
            client.close()
            logger.info("MongoDB connection closed")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Office Helpdesk and Maintenance Management System",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)
app.include_router(auth_router)
app.include_router(ticket_router)
app.include_router(comment_router)
app.include_router(user_router)
app.include_router(notification_router)
app.include_router(dashboard_router)
app.include_router(report_router)
app.include_router(audit_router)
app.include_router(technician_router)


@app.get("/", tags=["General"])
def root() -> dict[str, str]:
    """Return basic application information."""
    return {
        "message": "Welcome to HelpDeskPro API",
        "application": settings.PROJECT_NAME,
        "version": settings.APP_VERSION,
        "documentation": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Report that the API process is running."""
    return {
        "status": "healthy",
        "application": settings.PROJECT_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.now(UTC).isoformat(),
    }


@app.get("/health/ready", tags=["Health"])
def readiness_check(request: Request) -> dict[str, str]:
    """Report whether the API can reach MongoDB."""
    client: MongoClient | None = getattr(request.app.state, "mongo_client", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail={"status": "unhealthy", "database": "unavailable"},
        )

    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        logger.warning("MongoDB readiness check failed", exc_info=exc)
        raise HTTPException(
            status_code=503,
            detail={"status": "unhealthy", "database": "unavailable"},
        ) from exc

    return {"status": "ready", "database": "available"}
