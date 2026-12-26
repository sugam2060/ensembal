"""Queuing email and delivering what is queued."""

import logging
from typing import Any
from uuid import UUID

from aiosmtplib import SMTPRecipientsRefused
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from core.email import Mailer
from mail import repository
from mail.render import render

logger = logging.getLogger(__name__)

Sessions = async_sessionmaker[AsyncSession]  # the worker passes its own


class SendFailed(Exception):
    """Asks the queue to try again. Carries no address and no content: it is logged."""


async def queue_email(session: AsyncSession, to: str, template: str, data: dict[str, Any]) -> UUID:
    """Sent only if the caller's transaction commits. Returns at once."""
    return await repository.queue(session, to, template, data)


def is_permanent(error: Exception) -> bool:
    """The mail server refused this recipient for good, so trying again cannot help.

    Every other refusal is retried. A rejected login or sender is our own setting, and
    giving up would erase mail that only needed the setting fixed.
    """
    return isinstance(error, SMTPRecipientsRefused) and all(
        refusal.code >= 500 for refusal in error.recipients
    )


async def deliver(
    sessions: Sessions, email_id: UUID, mailer: Mailer, *, last_attempt: bool
) -> None:
    """One attempt. Raises SendFailed when another one is worth making."""
    async with sessions() as session:
        message = await repository.to_send(session, email_id)
    if message is None:  # already sent, given up, or purged
        return

    # No transaction is open while talking to the mail server.
    status, failure = "sent", None
    try:
        recipient, template, data = message
        email = render(template, data)
        await mailer.send(recipient, email.subject, email.text, email.html)
    except Exception as error:
        failure = type(error).__name__
        status = "failed" if last_attempt or is_permanent(error) else "queued"

    async with sessions() as session:
        await repository.record_attempt(session, email_id, status, failure)
        await session.commit()
    if failure:
        logger.warning("email %s %s: %s", email_id, status, failure)
    if status == "queued":
        raise SendFailed(failure)


async def purge_old_emails(sessions: Sessions) -> None:
    async with sessions() as session:
        await repository.purge(session)
        await session.commit()
