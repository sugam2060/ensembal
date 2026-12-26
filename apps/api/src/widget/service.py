"""What a website visitor can do. The key names an assistant; a session token permits.

Every step is its own short transaction, scoped to the key's account: none is open
while a model runs.
"""

import asyncio
import logging
import secrets
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from ipaddress import ip_address, ip_network
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from assistant import memory
from assistant.schemas import AgentConfig, AgentReply, Turn, Visit
from assistant.service import AgentService
from billing import ledger
from core import rate_limits
from core.config import get_settings
from core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    InsufficientCreditError,
    InvalidInputError,
    NotFoundError,
    TooManyRequestsError,
    UnauthorizedError,
)
from database.db_engine import set_tenant
from database.schema import Conversation, Message, MessageCitation, Ticket, WidgetSession
from llm.factory import metered_chat
from retrieval.service import documents_of
from widget import page, repository, stream
from widget.schemas import Appearance, Said, SessionInfo, Source, TicketIn, Transcript
from workspaces.service import published_settings

logger = logging.getLogger(__name__)

SESSION_SECONDS = 15 * 60
# Under the 5 minutes after which a conversation's claim counts as abandoned.
REPLY_SECONDS = 240
UNAVAILABLE = "Chat is unavailable right now."
FAILED = "Something went wrong. Please try again."


@dataclass(frozen=True)
class Site:
    """An assistant that is published, found by its public key."""

    tenant_id: UUID
    assistant_id: UUID
    version_id: UUID
    origins: list[str]


@dataclass(frozen=True)
class Visitor:
    site: Site
    session_id: UUID
    origin: str  # the website the session was given to


@dataclass(frozen=True)
class Reply:
    conversation_key: str
    events: stream.Events


@dataclass(frozen=True)
class _Ask:
    visitor: Visitor
    conversation_id: UUID
    message_id: UUID  # the widget's
    question: str
    said: list[Turn]  # everything before it
    summary: str
    summarized: int


def network_of(ip: str) -> str:
    """What one visitor is taken to be. An IPv6 user holds a whole /64 of addresses."""
    try:
        address = ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6:
        return str(ip_network(f"{ip}/64", strict=False))
    return ip


def _hash(secret: str) -> bytes:
    return sha256(secret.encode()).digest()


class WidgetService:
    def __init__(self, sessions: ledger.Sessions, agent: AgentService) -> None:
        self.sessions = sessions
        self.agent = agent

    async def site(self, key: str) -> Site:
        async with self.sessions() as session:
            found = await repository.resolve_key(session, key)
        if found is None:
            raise NotFoundError("unknown key")
        async with self.sessions() as session:
            set_tenant(session, found.tenant_id)
            published = await published_settings(session, found.assistant_id)
            if published is None:
                raise NotFoundError("this assistant is not published")
            origins = await repository.origins(session, found.assistant_id)
        return Site(found.tenant_id, found.assistant_id, published[0], origins)

    async def appearance(self, site: Site, origin: str) -> Appearance:
        self._listed(site, origin)
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            return await page.appearance(session, site.assistant_id)

    async def embed_page(self, site: Site) -> str:
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            config = await page.page_config(session, site.assistant_id)
        return await page.chat_page(site.assistant_id, config)

    def _listed(self, site: Site, origin: str) -> None:
        if origin not in site.origins:
            raise ForbiddenError("this website may not use this assistant")

    async def create_session(self, site: Site, origin: str, ip: str) -> SessionInfo:
        self._listed(site, origin)
        await rate_limits.limit(
            self.sessions,
            (self._bucket("session-ip", site, ip), 60, "hour"),
            (f"session:{site.assistant_id}", 2000, "hour"),
        )
        token = secrets.token_urlsafe(32)
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            await repository.clear_sessions(session, site.assistant_id)
            session.add(
                WidgetSession(
                    tenant_id=site.tenant_id,
                    assistant_id=site.assistant_id,
                    token_hash=_hash(token),
                    origin=origin,
                    expires_at=datetime.now(UTC) + timedelta(seconds=SESSION_SECONDS),
                )
            )
            await session.commit()
        return SessionInfo(token=token, expires_in=SESSION_SECONDS)

    async def authenticate(self, key: str, token: str) -> Visitor:
        site = await self.site(key)
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            found = await repository.live_session(session, site.assistant_id, _hash(token))
        # A website taken off the list loses the sessions it already had.
        if found is None or found.origin not in site.origins:
            raise UnauthorizedError("the session has expired")
        return Visitor(site, found.id, found.origin)

    async def start_reply(
        self, visitor: Visitor, message_id: UUID, message: str, resume_key: str | None, ip: str
    ) -> Reply:
        """Store the message and start answering it, or replay the answer it already has."""
        site, settings = visitor.site, get_settings()
        await rate_limits.limit(
            self.sessions,
            (f"chat:{visitor.session_id}", settings.widget_messages_per_minute, "minute"),
            (self._bucket("chat-ip", site, ip), 120, "hour"),
            (f"chat:{site.assistant_id}", 600, "hour"),
        )
        if not stream.reserve(
            site.assistant_id,
            settings.widget_max_replies,
            settings.widget_max_replies_per_assistant,
        ):
            raise TooManyRequestsError("the assistant is busy, try again in a moment")
        started = False
        try:
            key, events, ask = await self._accept(visitor, message_id, message, resume_key)
            if ask is not None:
                stream.start(self._answer(ask, events), site.assistant_id)
                started = True
        finally:
            if not started:
                stream.free(site.assistant_id)
        return Reply(key, events)

    async def _accept(
        self, visitor: Visitor, message_id: UUID, message: str, resume_key: str | None
    ) -> tuple[str, stream.Events, _Ask | None]:
        """Claim the conversation and store the message. No _Ask means a replay."""
        site, settings = visitor.site, get_settings()

        events: stream.Events = asyncio.Queue()
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            conversation = await self._resume(session, visitor, resume_key)
            if conversation is None:
                resume_key = secrets.token_urlsafe(32)
                # A first message sent again: the widget never got that chat's key.
                conversation = await repository.asked_in(session, visitor.session_id, message_id)
                if conversation is not None:
                    conversation.resume_hash = _hash(resume_key)
            if conversation is None:
                assert resume_key is not None
                conversation = Conversation(
                    id=uuid4(),
                    tenant_id=site.tenant_id,
                    assistant_id=site.assistant_id,
                    widget_session_id=visitor.session_id,
                    source="widget",
                    origin=visitor.origin,
                    resume_hash=_hash(resume_key),
                    summary="",
                    summarized=0,
                )
                session.add(conversation)
                await session.flush()
            assert resume_key is not None
            if not await repository.claim(session, conversation.id):
                raise ConflictError("the last message is still being answered")

            said = list(await repository.messages(session, conversation.id))
            asked = next((m for m in said if m.client_id == message_id and m.role == "user"), None)
            if asked is not None:
                answered = next(
                    (m for m in said if m.client_id == message_id and m.role == "assistant"), None
                )
                if answered is not None:
                    for event in await self._replay(session, answered):
                        events.put_nowait(event)
                    events.put_nowait(None)
                    await repository.release(session, conversation.id)
                    await session.commit()
                    return resume_key, events, None
                said = said[: said.index(asked)]
                message = asked.content
            else:
                if sum(m.role == "user" for m in said) >= settings.widget_turns_per_conversation:
                    raise ConflictError("this chat is long, please start a new chat")
                session.add(
                    Message(
                        tenant_id=site.tenant_id,
                        conversation_id=conversation.id,
                        assistant_version_id=site.version_id,
                        client_id=message_id,
                        role="user",
                        content=message,
                    )
                )
            ask = _Ask(
                visitor,
                conversation.id,
                message_id,
                message,
                [Turn(cast(Literal["user", "assistant"], m.role), m.content) for m in said],
                conversation.summary or "",
                conversation.summarized or 0,
            )
            await session.commit()
        return resume_key, events, ask

    async def transcript(self, visitor: Visitor, resume_key: str | None) -> Transcript:
        async with self.sessions() as session:
            set_tenant(session, visitor.site.tenant_id)
            conversation = await self._resume(session, visitor, resume_key)
            if conversation is None:
                return Transcript(messages=[])
            said = await repository.messages(session, conversation.id)
            sources = await self._sources(session, [m.id for m in said])
        return Transcript(
            messages=[
                Said(
                    role=cast(Literal["user", "assistant"], m.role),
                    text=m.content,
                    cannot_answer=m.status == "cannot_answer",
                    citations=sources.get(m.id, []),
                )
                for m in said
            ]
        )

    async def open_ticket(
        self, visitor: Visitor, data: TicketIn, resume_key: str | None, ip: str
    ) -> None:
        site = visitor.site
        await rate_limits.limit(
            self.sessions,
            (self._bucket("ticket-ip", site, ip), 5, "hour"),
            (f"ticket:{site.assistant_id}", 50, "hour"),
        )
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            conversation = await self._resume(session, visitor, resume_key)
            session.add(
                Ticket(
                    tenant_id=site.tenant_id,
                    assistant_id=site.assistant_id,
                    conversation_id=conversation.id if conversation else None,
                    email=data.email,
                    question=data.question,
                )
            )
            await session.commit()

    async def _answer(self, ask: _Ask, events: stream.Events) -> None:
        """Answer, save, then tell. Runs on its own: nobody has to be listening."""
        started = time.perf_counter()
        first: list[int] = []

        def on_text(piece: str) -> None:
            if not first:
                first.append(int((time.perf_counter() - started) * 1000))
            events.put_nowait(("text", {"delta": piece}))

        reply: AgentReply | None = None
        problem: tuple[str, bool] = (FAILED, False)
        try:
            try:
                async with asyncio.timeout(REPLY_SECONDS):  # calls already made still settle
                    reply = await self._ask_agent(ask, on_text)
            except (InsufficientCreditError, InvalidInputError):
                problem = (UNAVAILABLE, True)  # visitors are not told about money or models
            except AppError:
                pass
            except Exception as error:  # the type only: it can repeat what was said
                logger.warning("visitor reply failed: %s", type(error).__name__)
            latency = int((time.perf_counter() - started) * 1000)
            saved = await self._save(ask, reply, first[0] if first else None, latency)
            for event in saved:
                events.put_nowait(event)
            if reply is None:
                message, unavailable = problem
                events.put_nowait(("error", {"message": message, "unavailable": unavailable}))
        except Exception as error:  # not saved: say so, and let them ask again
            logger.error("reply not saved: %s", type(error).__name__)
            reply = None
            events.put_nowait(("error", {"message": FAILED, "unavailable": False}))
            await self._free(ask)
        finally:
            events.put_nowait(None)
        if reply is not None:
            await self._summarize(ask, reply)

    async def _free(self, ask: _Ask) -> None:
        async with self.sessions() as session:
            set_tenant(session, ask.visitor.site.tenant_id)
            await repository.release(session, ask.conversation_id)
            await session.commit()

    async def _ask_agent(self, ask: _Ask, on_text: Any) -> AgentReply:
        site = ask.visitor.site
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            published = await published_settings(session, site.assistant_id)
        if published is None or published[0] != site.version_id:
            raise InvalidInputError("the assistant changed while this was asked")
        _, settings = published
        keep = memory.KEEP if ask.summary else memory.SUMMARY_AFTER
        return await self.agent.answer(
            site.tenant_id,
            site.assistant_id,
            ask.question,
            memory.recent(ask.said, keep),
            AgentConfig(settings.model, settings.instructions, settings.tuning),
            version_id=site.version_id,
            visit=Visit(on_text, ask.summary),
        )

    async def _save(
        self, ask: _Ask, reply: AgentReply | None, first_token_ms: int | None, latency_ms: int
    ) -> list[tuple[str, dict[str, Any]]]:
        """Keep the reply, free the conversation and give the events that close it."""
        site = ask.visitor.site
        message = Message(
            id=uuid4(),
            tenant_id=site.tenant_id,
            conversation_id=ask.conversation_id,
            assistant_version_id=site.version_id,
            client_id=ask.message_id,
            role="assistant",
            content=reply.text.replace("\x00", "") if reply else "",  # Postgres takes no NUL
            status="error" if reply is None else "cannot_answer" if reply.refusal else "complete",
            cannot_answer_reason=reply.refusal if reply else None,
            cost_nanos=reply.cost_nanos if reply else None,
            first_token_ms=first_token_ms,
            latency_ms=latency_ms,
        )
        async with self.sessions() as session:
            set_tenant(session, site.tenant_id)
            session.add(message)
            await session.flush()
            if reply is not None and reply.citations:
                documents = await documents_of(
                    session, [c.passage.chunk_id for c in reply.citations]
                )
                session.add_all(
                    MessageCitation(
                        tenant_id=site.tenant_id,
                        message_id=message.id,
                        number=c.number,
                        document_id=documents[c.passage.chunk_id],
                        chunk_id=c.passage.chunk_id,
                    )
                    for c in reply.citations
                    if c.passage.chunk_id in documents  # deleted since it was found
                )
            await repository.release(session, ask.conversation_id)
            await session.commit()
        if reply is None:
            return []
        if reply.refusal:
            return [("cannot_answer", {})]
        sources = [
            Source(number=c.number, title=c.passage.title, page=c.passage.page).model_dump()
            for c in reply.citations
        ]
        return self._closing(message.id, reply.text, sources)

    async def _replay(self, session: Any, message: Message) -> list[tuple[str, dict[str, Any]]]:
        if message.status == "cannot_answer":
            return [("cannot_answer", {})]
        sources = await self._sources(session, [message.id])
        return self._closing(
            message.id, message.content, [s.model_dump() for s in sources.get(message.id, [])]
        )

    def _closing(
        self, message_id: UUID, text: str, sources: list[dict[str, Any]]
    ) -> list[tuple[str, dict[str, Any]]]:
        # `done` carries the whole checked text: the widget shows that, whatever streamed.
        done = {"message_id": str(message_id), "text": text, "citations": sources}
        return [*(("citation", s) for s in sources), ("done", done)]

    async def _summarize(self, ask: _Ask, reply: AgentReply) -> None:
        """After the visitor has the reply, so it adds no wait."""
        said = [*ask.said, Turn("user", ask.question), Turn("assistant", reply.text)]
        covers = len(said) - memory.KEEP
        if len(said) <= memory.SUMMARY_AFTER or covers <= ask.summarized:
            return
        site = ask.visitor.site
        try:
            async with self.sessions() as session:
                set_tenant(session, site.tenant_id)
                published = await published_settings(session, site.assistant_id)
            if published is None:
                return
            chat = await metered_chat(
                self.sessions,
                ledger.Payer(site.tenant_id, site.assistant_id),
                published[1].model,
                purpose="summary",
                max_output=memory.SUMMARY_OUTPUT,
                effort="low",
                from_widget=True,
            )
            summary = await memory.summarize(chat, ask.summary, said[ask.summarized : covers])
            async with self.sessions() as session:
                set_tenant(session, site.tenant_id)
                await repository.save_summary(session, ask.conversation_id, summary, covers)
                await session.commit()
        except Exception as error:  # the chat goes on with the last few messages
            logger.info("summary not made: %s", type(error).__name__)

    async def _resume(
        self, session: Any, visitor: Visitor, resume_key: str | None
    ) -> Conversation | None:
        if not resume_key:
            return None
        return await repository.resumable(
            session, visitor.site.assistant_id, visitor.origin, _hash(resume_key)
        )

    async def _sources(self, session: Any, message_ids: Sequence[UUID]) -> dict[UUID, list[Source]]:
        found: dict[UUID, list[Source]] = {}
        for message_id, number, title, at in await repository.citations(session, message_ids):
            found.setdefault(message_id, []).append(Source(number=number, title=title, page=at))
        return found

    def _bucket(self, kind: str, site: Site, ip: str) -> str:
        return f"{kind}:{site.assistant_id}:{_hash(network_of(ip)).hex()[:32]}"
