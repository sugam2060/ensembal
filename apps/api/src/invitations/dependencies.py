from typing import Annotated

from fastapi import Depends

from core.email import Mailer, get_mailer
from invitations.service import InvitationService


def get_invitation_service(mailer: Annotated[Mailer, Depends(get_mailer)]) -> InvitationService:
    return InvitationService(mailer)


InvitationServiceDep = Annotated[InvitationService, Depends(get_invitation_service)]
