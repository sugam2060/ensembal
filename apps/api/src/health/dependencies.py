"""Wiring for this module (NestJS: the providers list in @Module)."""

from typing import Annotated

from fastapi import Depends

from health.service import HealthService


def get_health_service() -> HealthService:
    return HealthService()


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]
