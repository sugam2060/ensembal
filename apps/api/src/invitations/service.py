import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from auth.schemas import MANAGERS, Access, AccountRole, CurrentUser, WorkspaceRole
from core.config import get_settings
from core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    TooManyRequestsError,
)
from database.db_engine import set_tenant
from database.schema import AssistantMember, Invitation, InvitationAssistant, Membership
from invitations import repository
from invitations.schemas import (
    EmailStatus,
    Grant,
    InvitationCreate,
    InvitationSummary,
    Joined,
)
from mail.service import queue_email

INVALID = "this invitation is not valid"


def hash_token(token: str) -> bytes:
    # A plain SHA-256 is enough: the token is 256 random bits, not a password.
    return hashlib.sha256(token.encode()).digest()


def to_summary(row: Invitation, email_status: str | None) -> InvitationSummary:
    assert row.id is not None
    return InvitationSummary(
        id=row.id,
        email=row.email,
        account_role=row.account_role,
        expires_at=row.expires_at,
        email_status=cast(EmailStatus | None, email_status),
    )


class InvitationService:
    async def create(self, access: Access, data: InvitationCreate) -> InvitationSummary:
        await self._limit(access.session, access.user.id, data.email.lower())
        return await self._issue(access, data)

    async def _issue(self, access: Access, data: InvitationCreate) -> InvitationSummary:
        if data.account_role == "admin" and access.role != "owner":
            raise ForbiddenError("only the owner can invite an admin")
        session, email = access.session, data.email.lower()
        settings = get_settings()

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
        link = f"{settings.dashboard_url.rstrip('/')}/invite/{token}"
        # Only queued here: the worker sends it, so nobody waits for the mail server.
        email_id = await queue_email(
            session,
            email,
            "You have been invited",
            f"Accept your invitation:\n\n{link}\n\n"
            f"The link expires in {settings.invitation_ttl_days} days.",
        )
        invitation = Invitation(
            tenant_id=access.tenant_id,
            email=email,
            account_role=data.account_role,
            token_hash=hash_token(token),
            invited_by=access.user.id,
            expires_at=datetime.now(UTC) + timedelta(days=settings.invitation_ttl_days),
            email_id=email_id,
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
        await session.commit()  # the invitation and its email, or neither
        return to_summary(invitation, "queued")

    async def resend(self, access: Access, invitation_id: UUID) -> InvitationSummary:
        """A new link to the same person with the same access. The old link stops working."""
        session = access.session
        found = await session.get(Invitation, invitation_id)
        if found is None:
            raise NotFoundError("invitation not found")
        # Counters before the invitation, the order create() locks them in: no deadlock.
        await self._limit(session, access.user.id, found.email)
        old = await repository.lock_invitation(session, invitation_id)
        if old is None or old.accepted_at or old.revoked_at:
            raise NotFoundError("invitation not found")
        grants = await repository.grants_of(access.session, invitation_id)
        return await self._issue(
            access,
            InvitationCreate(
                email=old.email,
                account_role=cast(Literal["admin", "member"], old.account_role),
                workspaces=[
                    Grant(assistant_id=g.assistant_id, role=cast(WorkspaceRole, g.role))
                    for g in grants
                ],
            ),
        )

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
        rows = await repository.pending(access.session)
        return [to_summary(invitation, status) for invitation, status in rows]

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
