from fastapi import APIRouter, status

from auth.dependencies import CurrentUserDep, ManagerAccess, MemberAccess
from database.dependencies import SessionDep
from tenants.dependencies import TenantServiceDep
from tenants.schemas import TenantCreate, TenantDetail, TenantSummary, TenantUpdate

router = APIRouter(prefix="/v1/tenants", tags=["accounts"])
me_router = APIRouter(prefix="/v1/me", tags=["me"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_tenant(
    data: TenantCreate, user: CurrentUserDep, session: SessionDep, service: TenantServiceDep
) -> TenantDetail:
    return await service.create(session, user, data)


@router.get("")
async def list_my_tenants(
    user: CurrentUserDep, session: SessionDep, service: TenantServiceDep
) -> list[TenantSummary]:
    return await service.list_for(session, user)


@router.get("/{tenant_id}")
async def get_tenant(access: MemberAccess, service: TenantServiceDep) -> TenantDetail:
    return await service.get(access)


@router.put("/{tenant_id}")
async def update_tenant(
    data: TenantUpdate, access: ManagerAccess, service: TenantServiceDep
) -> TenantDetail:
    return await service.update(access, data)


@me_router.post("/sync", status_code=status.HTTP_204_NO_CONTENT)
async def sync_my_name(
    user: CurrentUserDep, session: SessionDep, service: TenantServiceDep
) -> None:
    """No body: the name comes from the verified token, so it cannot be made up."""
    await service.sync_name(session, user)
