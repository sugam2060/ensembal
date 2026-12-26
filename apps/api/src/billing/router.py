from uuid import UUID

from fastapi import APIRouter

from auth.dependencies import ManagerAccess
from billing.dependencies import CreditServiceDep
from billing.schemas import CreditOverview, Transfer

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["credits"])


@router.get("/credits")
async def get_credits(access: ManagerAccess, service: CreditServiceDep) -> CreditOverview:
    return await service.overview(access.session, access.tenant_id)


@router.post("/assistants/{assistant_id}/credit-transfers")
async def transfer_credit(
    assistant_id: UUID, data: Transfer, access: ManagerAccess, service: CreditServiceDep
) -> CreditOverview:
    return await service.allocate(
        access.session, access.tenant_id, assistant_id, data.amount_nanos, access.user.id
    )
