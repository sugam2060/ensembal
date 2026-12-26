"""The worker's evaluation job."""

from uuid import UUID

from procrastinate import App, JobContext, RetryStrategy
from procrastinate.jobs import Status

from assistant.service import AgentService
from billing import ledger
from evals.runner import RunService
from llm.rerank import PATIENT
from retrieval.service import RetrievalService

QUEUE = "evals"
MAX_ATTEMPTS = 3


def run_service(sessions: ledger.Sessions) -> RunService:
    retrieval = RetrievalService(sessions, rank_waits=PATIENT)
    return RunService(sessions, retrieval, AgentService(sessions, retrieval))


def register(app: App, sessions: ledger.Sessions) -> None:
    # Only a fault outside the run itself gets here, such as the database being away.
    # Running again is safe: finished cases are skipped.
    retry = RetryStrategy(max_attempts=5, wait=60)

    @app.task(name="evals:run", queue=QUEUE, retry=retry)
    async def run(tenant_id: str, run_id: str) -> None:
        await run_service(sessions).execute(UUID(tenant_id), UUID(run_id))

    @app.periodic(cron="* * * * *")
    @app.task(
        name="evals:retry_stalled",
        queue="mail",  # not the eval queue, which a stuck job would block
        queueing_lock="evals:retry_stalled",
        pass_context=True,
    )
    async def retry_stalled(context: JobContext, timestamp: int) -> None:
        """A worker that died mid-run left its job running: hand it to another."""
        for job in await context.app.job_manager.get_stalled_jobs(queue=QUEUE):
            if job.attempts < MAX_ATTEMPTS - 1:
                await context.app.job_manager.retry_job(job)
                continue
            arguments = job.task_kwargs
            await run_service(sessions).stop(
                UUID(str(arguments["tenant_id"])), UUID(str(arguments["run_id"])), "interrupted"
            )
            await context.app.job_manager.finish_job(job, Status.FAILED, delete_job=True)
