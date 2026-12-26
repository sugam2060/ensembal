from uuid import UUID

from fastapi import APIRouter, status

from auth.dependencies import CurrentUserDep, ManagerAccess
from database.dependencies import SessionDep
from invitations.dependencies import InvitationServiceDep
from invitations.schemas import InvitationAccept, InvitationCreate, InvitationSummary, Joined

router = APIRouter(prefix="/v1", tags=["invitations"])


@router.post("/tenants/{tenant_id}/invitations", status_code=status.HTTP_201_CREATED)
async def invite(
    data: InvitationCreate, access: ManagerAccess, service: InvitationServiceDep
) -> InvitationSummary:
    return await service.create(access, data)


@router.get("/tenants/{tenant_id}/invitations")
async def list_invitations(
    access: ManagerAccess, service: InvitationServiceDep
) -> list[InvitationSummary]:
    return await service.list_pending(access)


@router.delete(
    "/tenants/{tenant_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def revoke_invitation(
    invitation_id: UUID, access: ManagerAccess, service: InvitationServiceDep
) -> None:
    await service.revoke(access, invitation_id)


@router.post(
    "/tenants/{tenant_id}/invitations/{invitation_id}/resend",
    status_code=status.HTTP_201_CREATED,
)
async def resend_invitation(
    invitation_id: UUID, access: ManagerAccess, service: InvitationServiceDep
) -> InvitationSummary:
    return await service.resend(access, invitation_id)


@router.post("/invitations/accept")
async def accept_invitation(
    data: InvitationAccept,
    user: CurrentUserDep,
    session: SessionDep,
    service: InvitationServiceDep,
) -> Joined:
    return await service.accept(session, user, data.token)
