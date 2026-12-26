"""The worker's parsing job."""

import logging
from functools import partial
from uuid import UUID

from procrastinate import App, JobContext, RetryStrategy
from procrastinate.jobs import Status

from billing.ledger import Payer
from billing.service import CreditService
from core.config import get_settings
from core.errors import InsufficientCreditError, StorageUnavailableError
from core.storage import get_storage
from ingestion import captions
from ingestion.indexing import Indexer
from ingestion.schemas import ParsedFile, ParseError, ParseJob
from ingestion.service import IngestionService, Sessions, Started
from llm.factory import metered_chat, metered_embedder, metered_parser

logger = logging.getLogger(__name__)

QUEUE = "ingestion"
MAX_ATTEMPTS = 3


def ingestion_service() -> IngestionService:
    return IngestionService(get_storage(get_settings()), CreditService())


async def index_version(
    sessions: Sessions, tenant_id: UUID, assistant_id: UUID, version_id: UUID
) -> None:
    settings = get_settings()
    if settings.openai_api_key is None:
        raise ParseError("not_configured")
    payer = Payer(tenant_id, assistant_id)

    describe = None
    if settings.anthropic_api_key is not None:  # otherwise figures keep their captions
        chat = await metered_chat(
            sessions,
            payer,
            settings.caption_model,
            purpose="caption",
            max_output=1024,
            effort="low",
        )
        describe = partial(captions.describe, chat)
    embedder = await metered_embedder(sessions, payer)
    indexer = Indexer(get_storage(settings), sessions, embedder, describe)
    try:
        await indexer.index(tenant_id, assistant_id, version_id)
    except (ParseError, InsufficientCreditError):
        raise
    except Exception as error:  # the type only: a provider can repeat the text
        logger.warning("indexing failed: %s", type(error).__name__)
        raise ParseError("indexing_failed") from error


def register(app: App, sessions: Sessions) -> None:
    # A store that is down is worth another try: a deleted document's files must go.
    # Every ten minutes for about a day. OSError: the same, on local disk.
    retry = RetryStrategy(
        max_attempts=150, wait=600, retry_exceptions=[StorageUnavailableError, OSError]
    )

    @app.task(name="ingestion:parse", queue=QUEUE, retry=retry)
    async def parse(tenant_id: str, version_id: str) -> None:
        async def parse_file(
            tenant: UUID,
            assistant: UUID,
            data: bytes,
            pages: list[int],
            job: ParseJob | None,
            started: Started,
        ) -> ParsedFile:
            parser = metered_parser(sessions, tenant, assistant)
            return await parser.parse(data, pages, job, started)

        await ingestion_service().process(
            sessions,
            UUID(tenant_id),
            UUID(version_id),
            parse=parse_file,
            index=partial(index_version, sessions),
            parser_version=get_settings().llama_parse_version,
        )

    @app.periodic(cron="* * * * *")
    @app.task(
        name="ingestion:retry_stalled",
        queue="mail",  # not the parsing queue, which its own stuck job would block
        queueing_lock="ingestion:retry_stalled",
        pass_context=True,
    )
    async def retry_stalled(context: JobContext, timestamp: int) -> None:
        """A worker that died mid-parse left its job running: hand it to another."""
        for job in await context.app.job_manager.get_stalled_jobs(queue=QUEUE):
            if job.attempts < MAX_ATTEMPTS - 1:
                await context.app.job_manager.retry_job(job)
                continue
            arguments = job.task_kwargs
            await ingestion_service().give_up(
                sessions, UUID(str(arguments["tenant_id"])), UUID(str(arguments["version_id"]))
            )
            await context.app.job_manager.finish_job(job, Status.FAILED, delete_job=True)
