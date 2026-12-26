"""What the worker runs."""

from uuid import UUID

from procrastinate import App, JobContext, RetryStrategy

from core.email import get_mailer
from mail import service

QUEUE = "mail"
# 6 attempts in all, waiting 5 s, 25 s, 2 min, 10 min and 52 min between them.
RETRIES = 5


def register(app: App, sessions: service.Sessions) -> None:
    @app.task(
        name="mail:send_email",  # queue_email() in the database defers it by this name
        queue=QUEUE,
        pass_context=True,
        retry=RetryStrategy(max_attempts=RETRIES, exponential_wait=5),
    )
    async def send_email(context: JobContext, email_id: str) -> None:
        await service.deliver(
            sessions,
            UUID(email_id),
            get_mailer(),
            last_attempt=context.job.attempts >= RETRIES,
        )

    @app.periodic(cron="* * * * *")
    @app.task(
        name="mail:retry_stalled",
        queue=QUEUE,
        queueing_lock="mail:retry_stalled",
        pass_context=True,
    )
    async def retry_stalled(context: JobContext, timestamp: int) -> None:
        """A worker that died mid-send left its job running: hand it to another."""
        for job in await context.app.job_manager.get_stalled_jobs(queue=QUEUE):
            await context.app.job_manager.retry_job(job)

    @app.periodic(cron="0 3 * * *")
    @app.task(name="mail:purge", queue=QUEUE, queueing_lock="mail:purge")
    async def purge(timestamp: int) -> None:
        await service.purge_old_emails(sessions)
