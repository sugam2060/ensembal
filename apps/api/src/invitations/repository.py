from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, text
from sqlmodel import col, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import (
    Assistant,
    EmailMessage,
    Invitation,
    InvitationAssistant,
    Membership,
)


async def find_by_token_hash(session: AsyncSession, token_hash: bytes) -> tuple[UUID, UUID] | None:
    """Runs before the tenant is known, through a narrow SECURITY DEFINER function."""
    connection = await session.connection()
    result = await connection.execute(
        text("SELECT tenant_id, invitation_id FROM find_invitation(:token_hash)"),
        {"token_hash": token_hash},
    )
    row = result.first()
    return (row.tenant_id, row.invitation_id) if row else None


async def lock_invitation(session: AsyncSession, invitation_id: UUID) -> Invitation | None:
    """FOR UPDATE: two simultaneous accepts cannot both use it."""
    query = (
        select(Invitation)
        .where(Invitation.id == invitation_id)
        .with_for_update()
        .execution_options(populate_existing=True)  # resend has read the row already
    )
    return (await session.exec(query)).first()


async def lock_pending(session: AsyncSession, email: str) -> Invitation | None:
    query = (
        select(Invitation)
        .where(
            col(Invitation.email) == email,
            col(Invitation.accepted_at).is_(None),
            col(Invitation.revoked_at).is_(None),
        )
        .with_for_update()
    )
    return (await session.exec(query)).first()


async def count_hit(session: AsyncSession, bucket: str) -> int:
    """Count one use in the current hour and return the total, in one statement."""
    connection = await session.connection()
    result = await connection.execute(
        text(
            "INSERT INTO rate_limits (bucket, window_start) "
            "VALUES (:bucket, date_trunc('hour', now())) "
            "ON CONFLICT (bucket, window_start) DO UPDATE SET hits = rate_limits.hits + 1 "
            "RETURNING hits"
        ),
        {"bucket": bucket},
    )
    return int(result.scalar_one())


async def pending(session: AsyncSession) -> Sequence[tuple[Invitation, str | None]]:
    """Each with how its email is doing; None once that record has been purged."""
    query = (
        select(Invitation, col(EmailMessage.status))
        # Only the id and status: the app may not read an address or a body there.
        .outerjoin(EmailMessage, col(EmailMessage.id) == col(Invitation.email_id))
        .where(col(Invitation.accepted_at).is_(None), col(Invitation.revoked_at).is_(None))
        .order_by(Invitation.email)
    )
    return (await session.exec(query)).all()


async def revoke_pending(session: AsyncSession, email: str) -> None:
    await session.exec(
        update(Invitation)
        .where(
            col(Invitation.email) == email,
            col(Invitation.accepted_at).is_(None),
            col(Invitation.revoked_at).is_(None),
        )
        .values(revoked_at=func.now())
    )


async def member_with_email(session: AsyncSession, email: str) -> bool:
    query = select(Membership.user_id).where(func.lower(col(Membership.email)) == email)
    return (await session.exec(query)).first() is not None


async def existing_assistants(session: AsyncSession, ids: list[UUID]) -> set[UUID]:
    query = select(Assistant.id).where(col(Assistant.id).in_(ids))
    return set((await session.exec(query)).all())


async def grants_of(session: AsyncSession, invitation_id: UUID) -> Sequence[InvitationAssistant]:
    query = select(InvitationAssistant).where(InvitationAssistant.invitation_id == invitation_id)
    return (await session.exec(query)).all()
