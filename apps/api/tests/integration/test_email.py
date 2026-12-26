"""The queue: what happens to an email between the request and the mail server."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from aiosmtplib import (
    SMTPAuthenticationError,
    SMTPConnectError,
    SMTPRecipientRefused,
    SMTPRecipientsRefused,
    SMTPResponseException,
    SMTPSenderRefused,
)
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from tests.integration.api_helpers import World, running, seed_world

from core.config import get_settings
from core.email import Mailer
from database.db_engine import get_session_factory
from mail.app import open_worker
from mail.tasks import RETRIES

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


class Failing(Mailer):
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def send(self, to: str, subject: str, body: str, html: str | None = None) -> None:
        raise self.error


DOWN = Failing(SMTPConnectError("connection refused"))


async def admin_sql(statement: str, **params: object) -> list[Any]:
    """As the superuser, to look at and arrange what the app itself may not."""
    url = get_settings().migration_database_url
    assert url is not None
    engine = create_async_engine(url.get_secret_value())
    async with engine.begin() as connection:
        result = await connection.execute(text(statement), params)
        rows = list(result) if result.returns_rows else []
    await engine.dispose()
    return rows


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    await admin_sql("DELETE FROM procrastinate_jobs")  # left by earlier tests
    async with running(await seed_world()) as ready:
        yield ready


def invitations(world: World) -> str:
    return f"/v1/tenants/{world.tenant_id}/invitations"


async def invite(world: World, **extra: object) -> str:
    body = {"email": world.users["newcomer"].email, **extra}
    status, created = await world.call("owner", "POST", invitations(world), body)
    assert status == 201 and isinstance(created, dict)
    return str(created["id"])


async def status_shown(world: World) -> object:
    _, listed = await world.call("owner", "GET", invitations(world))
    assert isinstance(listed, list)
    return listed[0]["email_status"]


async def stored(world: World) -> Any:
    query = "SELECT status, attempts, error, data FROM email_messages WHERE recipient = :to"
    (row,) = await admin_sql(query, to=world.users["newcomer"].email)
    return row


async def make_retries_due() -> None:
    await admin_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")


def token_in(body: str) -> str:
    return body.split("/invite/")[1].split()[0]


async def test_inviting_only_queues_the_email(world: World) -> None:
    await invite(world)

    assert await status_shown(world) == "queued"
    assert world.sent == []
    assert (await stored(world)).attempts == 0


async def test_the_invitation_is_sent_as_html_and_text(world: World) -> None:
    await invite(world)

    await world.deliver()

    link = f"/invite/{token_in(world.sent[0][1])}"
    assert "Accept invitation" in world.html[0] and world.html[0].count(link) == 3


async def test_an_outage_is_retried_until_the_email_goes_out(world: World) -> None:
    await invite(world)

    await world.deliver(DOWN)

    row = await stored(world)
    assert (row.status, row.attempts, row.error) == ("queued", 1, "SMTPConnectError")
    ((delay,),) = await admin_sql(
        "SELECT extract(epoch FROM scheduled_at - now()) FROM procrastinate_jobs "
        "WHERE status = 'todo' AND task_name = 'mail:send_email'"
    )
    assert 0 < delay <= 5

    await make_retries_due()
    await world.deliver()

    assert [to for to, _ in world.sent] == [world.users["newcomer"].email]
    row = await stored(world)
    assert (row.status, row.attempts, row.data) == ("sent", 2, None)
    assert await status_shown(world) == "sent"


async def test_after_the_last_retry_the_email_is_marked_failed(world: World) -> None:
    await invite(world)

    for _ in range(RETRIES + 1):
        await make_retries_due()
        await world.deliver(DOWN)

    row = await stored(world)
    assert (row.status, row.attempts, row.data) == ("failed", RETRIES + 1, None)
    assert await status_shown(world) == "failed"
    left = "SELECT count(*) FROM procrastinate_jobs WHERE task_name = 'mail:send_email'"
    assert (await admin_sql(left))[0][0] == 0


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (SMTPRecipientsRefused([SMTPRecipientRefused(550, "no such user", "a@b.c")]), "failed"),
        (SMTPRecipientsRefused([SMTPRecipientRefused(450, "mailbox busy", "a@b.c")]), "queued"),
        (SMTPResponseException(451, "try later"), "queued"),
        # Our own settings being wrong must not cost the email.
        (SMTPAuthenticationError(535, "bad key"), "queued"),
        (SMTPSenderRefused(550, "domain not verified", "no-reply@x.test"), "queued"),
        (SMTPResponseException(530, "login required"), "queued"),
    ],
)
async def test_only_a_refused_recipient_gives_up_at_once(
    world: World, error: Exception, status: str
) -> None:
    await invite(world)

    await world.deliver(Failing(error))

    assert (await stored(world)).status == status


async def test_a_job_abandoned_by_a_dead_worker_is_sent_by_another(world: World) -> None:
    await invite(world)
    await admin_sql("UPDATE procrastinate_jobs SET status = 'doing'")

    async with open_worker() as app:
        await app.tasks["mail:retry_stalled"].defer_async(timestamp=0)
    await world.deliver()

    assert (await stored(world)).status == "sent"


async def test_resending_replaces_the_link(world: World) -> None:
    grant = {"assistant_id": str(world.second), "role": "editor"}
    first_id = await invite(world, workspaces=[grant])
    await world.deliver()

    status, created = await world.call("admin", "POST", f"{invitations(world)}/{first_id}/resend")
    await world.deliver()

    assert status == 201 and isinstance(created, dict) and created["id"] != first_id
    old, new = (token_in(body) for _, body in world.sent)
    accept = "/v1/invitations/accept"
    assert (await world.call("newcomer", "POST", accept, {"token": old}))[0] == 404
    assert (await world.call("newcomer", "POST", accept, {"token": new}))[0] == 200
    _, listed = await world.call("newcomer", "GET", f"/v1/tenants/{world.tenant_id}/assistants")
    assert isinstance(listed, list) and [w["id"] for w in listed] == [str(world.second)]


async def test_who_and_what_can_be_resent(world: World) -> None:
    invitation_id = await invite(world, account_role="admin")
    url = f"{invitations(world)}/{invitation_id}"

    assert (await world.call("admin", "POST", f"{url}/resend"))[0] == 403
    assert (await world.call("owner", "DELETE", url))[0] == 204
    assert (await world.call("owner", "POST", f"{url}/resend"))[0] == 404


async def test_old_emails_are_purged(world: World) -> None:
    await invite(world)
    await admin_sql(
        "UPDATE email_messages SET created_at = now() - interval '8 days' WHERE recipient = :to",
        to=world.users["newcomer"].email,
    )

    async with open_worker() as app:
        await app.tasks["mail:purge"].defer_async(timestamp=0)
    await world.deliver()

    assert await status_shown(world) is None


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT data FROM email_messages",
        "SELECT recipient FROM email_messages",
        "INSERT INTO email_messages (recipient, template) VALUES ('a', 'b')",
        "UPDATE email_messages SET status = 'sent'",
        # The worker's side: bodies, and the queue that lists what is waiting.
        "SELECT * FROM email_to_send(gen_random_uuid())",
        "SELECT record_email_attempt(gen_random_uuid(), 'sent', NULL)",
        "SELECT purge_emails()",
        "SELECT args FROM procrastinate_jobs",
        "DELETE FROM procrastinate_jobs",
        "SET ROLE app_worker",
    ],
)
async def test_the_app_role_cannot_touch_emails_directly(statement: str) -> None:
    async with get_session_factory()() as session:
        with pytest.raises(DBAPIError, match="permission denied"):
            await (await session.connection()).execute(text(statement))


@pytest.mark.parametrize(
    "statement",
    ["SELECT data FROM email_messages", "SELECT * FROM tenants", "SELECT * FROM auth.user"],
)
async def test_the_worker_login_reaches_only_the_queue(statement: str) -> None:
    url = get_settings().worker_database_url
    assert url is not None
    engine = create_async_engine(url.get_secret_value())
    async with engine.connect() as connection:
        with pytest.raises(DBAPIError, match="permission denied|does not exist"):
            await connection.execute(text(statement))
    await engine.dispose()


async def test_the_dashboard_login_can_queue_and_nothing_more() -> None:
    url = get_settings().migration_database_url
    assert url is not None
    engine = create_async_engine(url.get_secret_value())
    queue = text("SELECT public.queue_email('a@example.com', 'verify-email', '{}')")
    async with engine.connect() as connection:
        await connection.execute(text("SET ROLE dashboard_auth"))
        assert (await connection.execute(queue)).scalar_one()
        for statement in (
            "SELECT id FROM public.email_messages",
            "SELECT * FROM public.email_to_send(gen_random_uuid())",
        ):
            await connection.execute(text("SAVEPOINT attempt"))
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(statement))
            await connection.execute(text("ROLLBACK TO SAVEPOINT attempt"))
    await engine.dispose()
