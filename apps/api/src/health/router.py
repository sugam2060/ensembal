"""HTTP layer only: parse, call the service, return (NestJS: controller)."""

from fastapi import APIRouter, HTTPException, status

from database.dependencies import SessionDep
from health.dependencies import HealthServiceDep
from health.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def read_health(service: HealthServiceDep) -> HealthStatus:
    return service.check()


@router.get("/ready")
async def read_ready(service: HealthServiceDep, session: SessionDep) -> HealthStatus:
    """Liveness is /health. This one fails while the database is unreachable."""
    if not await service.database_reachable(session):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database unreachable")
    return service.check()
