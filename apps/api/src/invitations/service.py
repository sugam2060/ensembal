import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from aiosmtplib import SMTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from auth.schemas import MANAGERS, Access, AccountRole, CurrentUser
from core.config import get_settings
from core.email import Mailer
from core.errors import (
    ConflictError,
    DeliveryError,
    ForbiddenError,
    NotFoundError,
    TooManyRequestsError,
)
from database.db_engine import set_tenant
from database.schema import AssistantMember, Invitation, InvitationAssistant, Membership
from invitations import repository
from invitations.schemas import InvitationCreate, InvitationSummary, Joined

logger = logging.getLogger(__name__)

INVALID = "this invitation is not valid"


def hash_token(token: str) -> bytes:
    # A plain SHA-256 is enough: the token is 256 random bits, not a password.
    return hashlib.sha256(token.encode()).digest()


def to_summary(row: Invitation) -> InvitationSummary:
    assert row.id is not None
    return InvitationSummary(
        id=row.id, email=row.email, account_role=row.account_role, expires_at=row.expires_at
    )


class InvitationService:
    def __init__(self, mailer: Mailer) -> None:
        self.mailer = mailer

    async def create(self, access: Access, data: InvitationCreate) -> InvitationSummary:
        if data.account_role == "admin" and access.role != "owner":
            raise ForbiddenError("only the owner can invite an admin")
        session, email = access.session, data.email.lower()
        settings = get_settings()
        await self._limit(session, access.user.id, email)

        pending = await repository.lock_pending(session, email)
        if pending and pending.account_role == "admin" and access.role != "owner":
            raise ForbiddenError("only the owner can replace an admin invitation")
        await repository.revoke_pending(session, email)  # the newest link is the only one
        # Checked after the lock: an accept that was in flight has committed by now.
        if await repository.member_with_email(session, email):
            raise ConflictError("this person is already a member")
        wanted = [g.assistant_id for g in data.workspaces]
        if set(wanted) != await repository.existing_assistants(session, wanted):
            raise NotFoundError("workspace not found")

        token = secrets.token_urlsafe(32)
        invitation = Invitation(
            tenant_id=access.tenant_id,
            email=email,
            account_role=data.account_role,
            token_hash=hash_token(token),
            invited_by=access.user.id,
            expires_at=datetime.now(UTC) + timedelta(days=settings.invitation_ttl_days),
        )
        session.add(invitation)
        try:
            await session.flush()
        except IntegrityError as error:  # two invitations for one address at once
            raise ConflictError("this address was just invited; try again") from error
        for grant in data.workspaces:
            session.add(
                InvitationAssistant(
                    tenant_id=access.tenant_id,
                    invitation_id=invitation.id,
                    assistant_id=grant.assistant_id,
                    role=grant.role,
                )
            )
        await session.commit()  # no transaction is held open while talking to SMTP

        link = f"{settings.dashboard_url.rstrip('/')}/invite/{token}"
        try:
            await self.mailer.send(
                email,
                "You have been invited",
                f"Accept your invitation:\n\n{link}\n\n"
                f"The link expires in {settings.invitation_ttl_days} days.",
            )
        except (SMTPException, OSError) as error:
            logger.warning("invitation email failed: %s", type(error).__name__)
            raise DeliveryError("the email could not be sent; invite them again") from error
        return to_summary(invitation)

    async def _limit(self, session: AsyncSession, user_id: str, email: str) -> None:
        """Stops a signed-in user from using invitations to flood an address."""
        settings = get_settings()
        recipient = hash_token(email).hex()  # no addresses in the counter table
        for bucket, limit in (
            (f"invite-by:{user_id}", settings.invitations_per_user_per_hour),
            (f"invite-to:{recipient}", settings.invitations_per_recipient_per_hour),
        ):
            if await repository.count_hit(session, bucket) > limit:
                raise TooManyRequestsError("too many invitations; try again later")

    async def list_pending(self, access: Access) -> list[InvitationSummary]:
        return [to_summary(i) for i in await repository.pending(access.session)]

    async def revoke(self, access: Access, invitation_id: UUID) -> None:
        invitation = await repository.lock_invitation(access.session, invitation_id)
        if invitation is None or invitation.accepted_at or invitation.revoked_at:
            raise NotFoundError("invitation not found")
        if invitation.account_role == "admin" and access.role != "owner":
            raise ForbiddenError("only the owner can revoke an admin invitation")
        invitation.revoked_at = datetime.now(UTC)
        access.session.add(invitation)
        await access.session.commit()

    async def accept(self, session: AsyncSession, user: CurrentUser, token: str) -> Joined:
        found = await repository.find_by_token_hash(session, hash_token(token))
        if found is None:
            raise NotFoundError(INVALID)
        tenant_id, invitation_id = found
        await session.commit()  # end the lookup, so the next transaction is tenant scoped
        set_tenant(session, tenant_id)

        invitation = await repository.lock_invitation(session, invitation_id)
        if (
            invitation is None
            or invitation.accepted_at
            or invitation.revoked_at
            or invitation.expires_at <= datetime.now(UTC)
        ):
            raise NotFoundError(INVALID)
        # The inviter must still be allowed to do what they did.
        inviter = await session.get(Membership, (tenant_id, invitation.invited_by))
        allowed = {"owner"} if invitation.account_role == "admin" else MANAGERS
        if inviter is None or inviter.role not in allowed:
            raise NotFoundError(INVALID)
        if invitation.email != user.email:
            raise ForbiddenError("this invitation was sent to a different email")
        if await session.get(Membership, (tenant_id, user.id)) is not None:
            raise ConflictError("you are already a member")

        session.add(
            Membership(
                tenant_id=tenant_id,
                user_id=user.id,
                role=invitation.account_role,
                email=user.email,
                name=user.name,
            )
        )
        await session.flush()
        for grant in await repository.grants_of(session, invitation_id):
            session.add(
                AssistantMember(
                    tenant_id=tenant_id,
                    assistant_id=grant.assistant_id,
                    user_id=user.id,
                    role=grant.role,
                )
            )
        invitation.accepted_at = datetime.now(UTC)
        session.add(invitation)
        role = cast(AccountRole, invitation.account_role)
        await session.commit()
        return Joined(tenant_id=tenant_id, role=role)
