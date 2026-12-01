from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.core.dependencies import require_roles
from app.repositories.business_repository import get_audit_logs

router = APIRouter(
    prefix="/api/v1/audit-logs",
    tags=["Audit Logs"],
)


@router.get("/", dependencies=[Depends(require_roles("ADMIN"))])
def list_audit_logs(
    request: Request,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    """List append-only audit entries; administrators only."""
    logs = get_audit_logs(
        request.app.state.database,
        skip=skip,
        limit=limit,
    )
    return {"count": len(logs), "skip": skip, "limit": limit, "logs": logs}
