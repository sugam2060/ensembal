from typing import Annotated

from fastapi import Depends

from tenants.service import TenantService


def get_tenant_service() -> TenantService:
    return TenantService()


TenantServiceDep = Annotated[TenantService, Depends(get_tenant_service)]
