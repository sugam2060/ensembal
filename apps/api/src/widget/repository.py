from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, text
from sqlmodel import col, delete, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import (
    AllowedOrigin,
    Chunk,
    Conversation,
    Document,
    Message,
    MessageCitation,
    PublishableKey,
    Ticket,
    WidgetSession,
)

# A conversation can be carried on for this long.
IDLE = "interval '30 minutes'"
AGE = "interval '24 hours'"
# A reply still "going" after this long died with its process.
STUCK = "interval '5 minutes'"


async def resolve_key(session: AsyncSession, key: str) -> Row[Any] | None:
    """Runs before the tenant is known, through a narrow SECURITY DEFINER function."""
    connection = await session.connection()
    result = await connection.execute(
        text("SELECT tenant_id, assistant_id FROM resolve_publishable_key(:key)"), {"key": key}
    )
    return result.first()


async def origins(session: AsyncSession, assistant_id: UUID) -> list[str]:
    query = (
        select(AllowedOrigin.origin)
        .where(col(AllowedOrigin.assistant_id) == assistant_id)
        .order_by(AllowedOrigin.origin)
    )
    return list((await session.exec(query)).all())


async def clear_origins(session: AsyncSession, assistant_id: UUID) -> None:
    await session.exec(delete(AllowedOrigin).where(col(AllowedOrigin.assistant_id) == assistant_id))


async def active_key(session: AsyncSession, assistant_id: UUID) -> str | None:
    query = select(PublishableKey.key).where(
        col(PublishableKey.assistant_id) == assistant_id, col(PublishableKey.revoked_at).is_(None)
    )
    return (await session.exec(query)).first()


async def revoke_keys(session: AsyncSession, assistant_id: UUID) -> None:
    await session.exec(
        update(PublishableKey)
        .where(
            col(PublishableKey.assistant_id) == assistant_id,
            col(PublishableKey.revoked_at).is_(None),
        )
        .values(revoked_at=func.now())
    )


async def live_session(
    session: AsyncSession, assistant_id: UUID, token_hash: bytes
) -> WidgetSession | None:
    query = select(WidgetSession).where(
        col(WidgetSession.assistant_id) == assistant_id,
        col(WidgetSession.token_hash) == token_hash,
        col(WidgetSession.expires_at) > func.now(),
    )
    return (await session.exec(query)).first()


async def clear_sessions(session: AsyncSession, assistant_id: UUID) -> None:
    await session.exec(
        delete(WidgetSession).where(
            col(WidgetSession.assistant_id) == assistant_id,
            col(WidgetSession.expires_at) < text("now() - interval '1 day'"),
        )
    )


async def asked_in(
    session: AsyncSession, widget_session_id: UUID, client_id: UUID
) -> Conversation | None:
    """The conversation this session already sent the message to."""
    rows = await session.exec(
        select(Conversation)
        .join(Message, col(Message.conversation_id) == col(Conversation.id))
        .where(
            Conversation.widget_session_id == widget_session_id,
            Message.client_id == client_id,
            Message.role == "user",
        )
    )
    return rows.first()


async def resumable(
    session: AsyncSession, assistant_id: UUID, origin: str, resume_hash: bytes
) -> Conversation | None:
    query = select(Conversation).where(
        col(Conversation.assistant_id) == assistant_id,
        col(Conversation.origin) == origin,
        col(Conversation.resume_hash) == resume_hash,
        col(Conversation.last_message_at) > text(f"now() - {IDLE}"),
        col(Conversation.created_at) > text(f"now() - {AGE}"),
    )
    return (await session.exec(query)).first()


async def claim(session: AsyncSession, conversation_id: UUID) -> bool:
    """One statement, so of two requests at once only one gets to answer."""
    result = await session.exec(
        update(Conversation)
        .where(
            col(Conversation.id) == conversation_id,
            col(Conversation.answering_since).is_(None)
            | (col(Conversation.answering_since) < text(f"now() - {STUCK}")),
        )
        .values(answering_since=func.now(), last_message_at=func.now())
    )
    return bool(result.rowcount)


async def release(session: AsyncSession, conversation_id: UUID) -> None:
    await session.exec(
        update(Conversation)
        .where(col(Conversation.id) == conversation_id)
        .values(answering_since=None, last_message_at=func.now())
    )


async def save_summary(
    session: AsyncSession, conversation_id: UUID, summary: str, covers: int
) -> None:
    await session.exec(
        update(Conversation)
        .where(col(Conversation.id) == conversation_id, col(Conversation.summarized) < covers)
        .values(summary=summary, summarized=covers)
    )


async def messages(session: AsyncSession, conversation_id: UUID) -> Sequence[Message]:
    """What was said, oldest first. Failed replies were never said."""
    query = (
        select(Message)
        .where(col(Message.conversation_id) == conversation_id, col(Message.status) != "error")
        .order_by(col(Message.created_at))
    )
    return (await session.exec(query)).all()


async def citations(
    session: AsyncSession, message_ids: Sequence[UUID]
) -> Sequence[tuple[UUID, int, str, int | None]]:
    query = (
        select(MessageCitation.message_id, MessageCitation.number, Document.title, Chunk.page)
        .join(Document, col(Document.id) == col(MessageCitation.document_id))
        .outerjoin(Chunk, col(Chunk.id) == col(MessageCitation.chunk_id))
        .where(col(MessageCitation.message_id).in_(message_ids))
        .order_by(col(MessageCitation.number))
    )
    return (await session.exec(query)).all()


async def tickets(session: AsyncSession, assistant_id: UUID) -> Sequence[Ticket]:
    query = (
        select(Ticket)
        .where(col(Ticket.assistant_id) == assistant_id)
        .order_by(col(Ticket.created_at).desc())
        .limit(200)
    )
    return (await session.exec(query)).all()


async def ticket(session: AsyncSession, assistant_id: UUID, ticket_id: UUID) -> Ticket | None:
    query = select(Ticket).where(
        col(Ticket.id) == ticket_id, col(Ticket.assistant_id) == assistant_id
    )
    return (await session.exec(query)).first()


async def delete_expired(session: AsyncSession) -> None:
    """This account's conversations older than it keeps them. Their messages go with them."""
    await session.exec(
        delete(Conversation).where(
            col(Conversation.last_message_at)
            < text(
                "now() - make_interval(days => (SELECT t.conversation_retention_days "
                "FROM tenants t WHERE t.id = conversations.tenant_id))"
            )
        )
    )


async def expired_tenants(session: AsyncSession, limit: int) -> list[UUID]:
    connection = await session.connection()
    result = await connection.execute(
        text("SELECT tenant_id FROM tenants_with_expired_conversations(:limit)"), {"limit": limit}
    )
    return [row.tenant_id for row in result]
