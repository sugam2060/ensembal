from typing import Annotated

from fastapi import Depends

from invitations.service import InvitationService

InvitationServiceDep = Annotated[InvitationService, Depends(InvitationService)]
