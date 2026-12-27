"""Running one failed or unrun case of a run again.

It counts only when it fills a case that never ran, under the settings the run
recorded: that is finishing the run, not choosing its results. Anything else is a
trial with the draft as it is now, kept apart from the results the gate reads.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from billing import ledger
from billing.service import CreditService
from core.errors import ConflictError, InsufficientCreditError, NotFoundError
from database.db_engine import set_tenant
from database.schema import EvalCase, EvalRerun, EvalResult, EvalRun
from evals import repository
from evals.runner import CHANGED, RunService, Stopped, case_digest
from evals.schemas import NotRun, RerunInfo, Rerunnable, RunDetail
from llm.factory import check_chat_key, require_search_keys
from retrieval.service import live_version_ids
from workspaces.schemas import Tuning
from workspaces.service import draft_settings, draft_version_id

logger = logging.getLogger(__name__)

SETTINGS = ("model", "instructions", "tuning", "documents")


async def queue_rerun(session: AsyncSession, tenant_id: UUID, run_id: UUID, case_id: UUID) -> None:
    await session.exec(select(func.queue_eval_rerun(tenant_id, run_id, case_id)))


@dataclass(frozen=True)
class Draft:
    """The draft as it is now: what a trial uses."""

    version_id: UUID
    config: dict[str, Any]  # the same keys a run records


async def draft_now(session: AsyncSession, assistant_id: UUID) -> Draft | None:
    version_id = await draft_version_id(session, assistant_id)
    if version_id is None:
        return None
    settings = await draft_settings(session, assistant_id)
    return Draft(
        version_id,
        {
            "model": settings.model,
            "instructions": settings.instructions,
            "tuning": settings.tuning.model_dump(),
            "documents": [str(v) for v in await live_version_ids(session, assistant_id)],
        },
    )


def same_settings(run: EvalRun, draft: Draft) -> bool:
    if draft.version_id != run.assistant_version_id:
        return False
    used, now = run.config, draft.config
    return (
        used.get("model") == now["model"]
        and used.get("instructions") == now["instructions"]
        and used.get("tuning") == Tuning.model_validate(now["tuning"]).model_dump()
        and set(used.get("documents", [])) == set(now["documents"])
    )


def rerunnable(
    run: EvalRun,
    draft: Draft | None,
    case: EvalCase | None,
    quotes: list[str],
    result: EvalResult | None,
) -> Rerunnable | None:
    """Whether this case of this run may be run again, and whether that would count."""
    if draft is None or case is None or run.status in ("queued", "running"):
        return None
    if result is not None and result.passed:
        return None
    never_ran = result is None or result.outcome == "error"
    unchanged = (
        run.status == "failed"
        and run.error not in CHANGED
        and same_settings(run, draft)
        and case_digest(case, quotes) == run.config.get("digests", {}).get(str(case.id))
    )
    return "counts" if never_ran and unchanged else "trial"


def info(rerun: EvalRerun) -> RerunInfo:
    assert rerun.created_at is not None
    return RerunInfo.model_validate(
        {
            **(rerun.result or {}),
            "counts": rerun.counts,
            "status": rerun.status or "queued",
            "error": rerun.error,
            "cost_nanos": rerun.cost_nanos or 0,
            "created_at": rerun.created_at,
        }
    )


class RerunService:
    def __init__(self, sessions: ledger.Sessions, runs: RunService) -> None:
        self.sessions = sessions
        self.runs = runs

    async def request(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        run_id: UUID,
        case_id: UUID,
    ) -> RerunInfo:
        if await repository.lock_assistant(session, assistant_id) is None:
            raise NotFoundError("assistant not found")
        run = await repository.run_of(session, assistant_id, run_id)
        if run is None or str(case_id) not in run.config.get("cases", []):
            raise NotFoundError("case not found in this run")
        suite = run.suite or "agent"
        if await repository.active_run(session, assistant_id, suite):
            raise ConflictError("a run is already going")
        if await repository.active_rerun(session, assistant_id, suite):
            raise ConflictError("another case is being run, wait for it")
        case = await repository.case_of(session, assistant_id, case_id)
        sources = await repository.sources_of(session, [case_id])
        draft = await draft_now(session, assistant_id)
        kind = rerunnable(
            run,
            draft,
            case,
            [s.quote for s in sources.get(case_id, [])],
            await session.get(EvalResult, (run_id, case_id)),
        )
        if kind is None or draft is None:
            raise ConflictError("only a failed or unrun case can be run again")

        # A counting one uses the run's own settings, which are the draft's here.
        config = {key: draft.config[key] for key in SETTINGS}
        await self._require(session, assistant_id, run, 1, config)
        reply = info(await self._queue(session, tenant_id, run_id, case_id, kind, config))
        await session.commit()
        return reply

    async def try_again(
        self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID, run: EvalRun
    ) -> None:
        """A trial of every failed case, with the draft as this transaction leaves it."""
        assert run.id is not None
        cases = {
            c.id for c in await repository.cases_of(session, assistant_id, run.suite or "agent")
        }
        failed = [
            r.case_id
            for r in await repository.results_of(session, run.id)
            if not r.passed and r.case_id in cases
        ]
        draft = await draft_now(session, assistant_id)
        if draft is None or not failed:
            raise ConflictError("there is no failed case to try again")
        await self._require(session, assistant_id, run, len(failed), draft.config)
        # Always trials, even if nothing was changed: a failed case never counts again.
        for case_id in failed:
            await self._queue(session, tenant_id, run.id, case_id, "trial", draft.config)

    async def estimate(
        self,
        session: AsyncSession,
        suite: str,
        cases: int,
        config: dict[str, Any],
        judge_model: str,
    ) -> int:
        tuning = Tuning.model_validate(config["tuning"])
        return await self.runs.estimate(session, suite, cases, config["model"], judge_model, tuning)

    async def _require(
        self,
        session: AsyncSession,
        assistant_id: UUID,
        run: EvalRun,
        cases: int,
        config: dict[str, Any],
    ) -> None:
        require_search_keys()
        await check_chat_key(session, run.judge_model)
        suite = run.suite or "agent"
        if suite == "agent":
            await check_chat_key(session, config["model"])
        estimate = await self.estimate(session, suite, cases, config, run.judge_model)
        if await CreditService().available(session, assistant_id) < estimate:
            raise InsufficientCreditError("not enough credit to run this again")

    async def _queue(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        run_id: UUID,
        case_id: UUID,
        kind: Rerunnable,
        config: dict[str, Any],
    ) -> EvalRerun:
        rerun = await session.get(EvalRerun, (run_id, case_id))
        if rerun is None:
            rerun = EvalRerun(
                tenant_id=tenant_id, run_id=run_id, case_id=case_id, counts=False, config={}
            )
            session.add(rerun)
        rerun.counts, rerun.config = kind == "counts", config
        rerun.status, rerun.error, rerun.result, rerun.finished_at = "queued", None, None, None
        rerun.created_at = datetime.now(UTC)
        await session.flush()
        await queue_rerun(session, tenant_id, run_id, case_id)
        return rerun

    async def detail(self, session: AsyncSession, assistant_id: UUID, run_id: UUID) -> RunDetail:
        """A run with what can be run again, and what came of doing so."""
        detail = await self.runs.run(session, assistant_id, run_id)
        run = await repository.run_of(session, assistant_id, run_id)
        assert run is not None
        ids = [UUID(c) for c in run.config.get("cases", [])]
        cases = {
            c.id: c for c in await repository.cases_of(session, assistant_id, run.suite or "agent")
        }
        sources = await repository.sources_of(session, ids)
        results = {r.case_id: r for r in await repository.results_of(session, run_id)}
        reruns = await repository.reruns_of(session, run_id)
        draft = await draft_now(session, assistant_id)
        detail.rerunning = any(r.status in ("queued", "running") for r in reruns.values())

        def kind(case_id: UUID) -> Rerunnable | None:
            if detail.rerunning:  # one at a time
                return None
            quotes = [s.quote for s in sources.get(case_id, [])]
            return rerunnable(run, draft, cases.get(case_id), quotes, results.get(case_id))

        for result in detail.results:
            result.rerunnable = kind(result.case_id)
            if found := reruns.get(result.case_id):
                result.rerun = info(found)
        for case_id in ids:
            if case_id in results:
                continue
            case, found = cases.get(case_id), reruns.get(case_id)
            detail.not_run.append(
                NotRun(
                    case_id=case_id,
                    question=case.question if case else None,
                    rerunnable=kind(case_id),
                    rerun=info(found) if found else None,
                )
            )
        return detail

    # --- in the worker ---

    async def execute(self, tenant_id: UUID, run_id: UUID, case_id: UUID) -> None:
        try:
            await self._execute(tenant_id, run_id, case_id)
        except InsufficientCreditError:
            await self.fail(tenant_id, run_id, case_id, "insufficient_credit")
        except Exception as error:  # the type only: it can carry document text
            logger.warning("eval re-run of case %s failed: %s", case_id, type(error).__name__)
            await self.fail(tenant_id, run_id, case_id, "internal")

    async def fail(self, tenant_id: UUID, run_id: UUID, case_id: UUID, reason: str) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            rerun = await session.get(EvalRerun, (run_id, case_id))
            if rerun is None or rerun.status == "done":
                return
            rerun.status, rerun.error = "failed", reason
            rerun.finished_at = datetime.now(UTC)
            await session.commit()

    async def _execute(self, tenant_id: UUID, run_id: UUID, case_id: UUID) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            rerun = await session.get(EvalRerun, (run_id, case_id))
            run = await session.get(EvalRun, run_id)
            if rerun is None or run is None or rerun.status in ("done", "failed"):
                return
            case = await repository.case_of(session, run.assistant_id, case_id)
            sources = await repository.sources_of(session, [case_id])
            earlier = await session.get(EvalResult, (run_id, case_id))
            live = {str(v) for v in await live_version_ids(session, run.assistant_id)}
            rerun.status = "running"
            await session.commit()
        quotes = [s.quote for s in sources.get(case_id, [])]
        if case is None:
            await self.fail(tenant_id, run_id, case_id, "changed")
            return

        # Filled already: the job was retried after its result was kept.
        kept = rerun.counts and earlier is not None and earlier.outcome != "error"
        result: EvalResult | None = None
        if not kept:
            if rerun.counts and (
                run.status != "failed"
                or live != set(run.config["documents"])
                or case_digest(case, quotes) != run.config.get("digests", {}).get(str(case_id))
            ):
                await self.fail(tenant_id, run_id, case_id, "changed")
                return
            judge, chat = await self.runs.judge_for(tenant_id, run)
            used = run if rerun.counts else self._trial(run, rerun.config)
            result = await self.runs.evaluate(tenant_id, used, case, quotes, judge, chat)
        spent = (result.cost_nanos or 0) if result else 0
        if rerun.counts:
            if result is not None:
                await self.runs.keep(tenant_id, result)
            await self._finish_if_full(tenant_id, run_id)

        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            stored = await session.get(EvalRerun, (run_id, case_id))
            if stored is None:
                return
            stored.status, stored.finished_at = "done", datetime.now(UTC)
            stored.cost_nanos = (stored.cost_nanos or 0) + spent
            if result is not None and not stored.counts:
                stored.result = {
                    "outcome": result.outcome,
                    "passed": result.passed,
                    "answer": result.answer,
                    "judge_reason": result.judge_reason,
                    "scores": result.scores,
                }
            await session.commit()

    def _trial(self, run: EvalRun, config: dict[str, Any]) -> EvalRun:
        """The run as the draft is now, for judging one case. Never saved."""
        return EvalRun(
            id=run.id,
            tenant_id=run.tenant_id,
            assistant_id=run.assistant_id,
            assistant_version_id=run.assistant_version_id,
            suite=run.suite,
            judge_model=run.judge_model,
            test_set_hash=run.test_set_hash,
            thresholds=run.thresholds,
            config=config,
        )

    async def _finish_if_full(self, tenant_id: UUID, run_id: UUID) -> None:
        """Once every case has run, the run gets its verdict as any other run does."""
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            run = await session.get(EvalRun, run_id)
            results = await repository.results_of(session, run_id)
        if run is None or run.status != "failed":
            return
        ran = {str(r.case_id) for r in results if r.outcome != "error"}
        if ran == set(run.config["cases"]):
            try:
                await self.runs.finish(tenant_id, run_id)
            except Stopped as stopped:  # a document changed as the last case was judged
                await self.runs.stop(tenant_id, run_id, str(stopped))
