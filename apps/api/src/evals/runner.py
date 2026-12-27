"""Starting a run, running its cases, and reading what came of it.

A run records the settings and case ids it started with. Each result is committed as
it finishes, so a run that stops and resumes does not pay for a finished case again.
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from assistant.schemas import AgentConfig
from assistant.service import AgentService
from billing import ledger
from billing.service import CreditService
from catalogue.service import CatalogueService
from core.config import get_settings
from core.errors import ConflictError, InsufficientCreditError, NotFoundError
from database.db_engine import set_tenant
from database.schema import Assistant, EvalAdvice, EvalCase, EvalResult, EvalRun
from evals import repository
from evals.diagnosis import cause, could_not_run
from evals.estimate import run_estimate
from evals.gate import Gate, failures, shared_rates
from evals.metrics import Judge, RagasJudge, recall_and_rank
from evals.schemas import Agreement, Expected, ResultInfo, RunDetail, RunInfo, Suite
from llm.factory import (
    check_chat_key,
    metered_chat,
    require_chat_key,
    require_search_keys,
)
from llm.metered import MeteredChat
from retrieval.service import RetrievalService, live_version_ids
from workspaces.schemas import Tuning
from workspaces.service import draft_version_id, frozen_versions

logger = logging.getLogger(__name__)

JUDGE_OUTPUT = 4096
MIN_RECALL = 0.8  # context recall that passes a retrieval case without its quotes
MIN_FAITHFUL = 0.8
MAX_ERRORS_IN_A_ROW = 3  # a provider that is down is still paid for timed-out calls
# What a run judged no longer exists: only a new run can give a verdict.
CHANGED = ("cases_changed", "documents_changed")

Queue = Callable[[AsyncSession, UUID, UUID], Any]


async def queue_run(session: AsyncSession, tenant_id: UUID, run_id: UUID) -> None:
    """The app may not write jobs: this database function queues this kind only."""
    await session.exec(select(func.queue_eval_run(tenant_id, run_id)))


class Stopped(Exception):
    """The run cannot go on; the reason is kept on it."""


def _documents(run: EvalRun) -> list[UUID]:
    return [UUID(v) for v in run.config["documents"]]


def case_digest(case: EvalCase, quotes: Sequence[str]) -> str:
    row = [case.question, case.expected, case.reference_answer, bool(case.critical), sorted(quotes)]
    return hashlib.sha256(json.dumps(row).encode()).hexdigest()


def test_set_hash(cases: Sequence[EvalCase], quotes: dict[UUID, list[str]]) -> bytes:
    """Equal hashes mean two runs answered the same questions."""
    rows = sorted(
        [
            str(c.id),
            c.question,
            c.expected,
            c.reference_answer,
            bool(c.critical),
            sorted(quotes.get(c.id, [])),
        ]
        for c in cases
    )
    return hashlib.sha256(json.dumps(rows).encode()).digest()


def current_gate() -> Gate:
    settings = get_settings()
    return Gate(settings.eval_min_cases, settings.eval_min_pass_rate, settings.eval_max_drop)


async def compared_with_published(
    session: AsyncSession, run: EvalRun, results: Sequence[EvalResult]
) -> tuple[tuple[float, float] | None, UUID | None]:
    """How this run and the published version did on the questions both were asked.

    A question counts as the same only if it has not been edited.
    """
    assistant = await session.get(Assistant, run.assistant_id)
    if assistant is None:
        return None, None
    # Turned off is not forgotten: the newest version published still sets the bar.
    published = assistant.published_version_id
    if published is None:
        newest = await frozen_versions(session, run.assistant_id)
        published = newest[0].id if newest else None
    if published is None:
        return None, None
    earlier = await repository.published_run(session, published, run.suite or "agent")
    if earlier is None or earlier.id is None:
        return None, None

    def marks(source: EvalRun, rows: Sequence[EvalResult]) -> dict[tuple[str, str], bool]:
        digests = source.config.get("digests", {})
        return {
            (str(r.case_id), digests[str(r.case_id)]): bool(r.passed)
            for r in rows
            if str(r.case_id) in digests
        }

    before = await repository.results_of(session, earlier.id)
    return shared_rates(marks(earlier, before), marks(run, results)), earlier.id


async def approved_cases(
    session: AsyncSession, assistant_id: UUID, suite: str
) -> tuple[list[EvalCase], dict[UUID, list[str]]]:
    cases = [
        c for c in await repository.cases_of(session, assistant_id, suite) if c.status == "approved"
    ]
    sources = await repository.sources_of(session, [c.id for c in cases if c.id])
    return cases, {case: [s.quote for s in rows] for case, rows in sources.items()}


class RunService:
    def __init__(
        self, sessions: ledger.Sessions, retrieval: RetrievalService, agent: AgentService
    ) -> None:
        self.sessions = sessions
        self.retrieval = retrieval
        self.agent = agent

    async def estimate(
        self,
        session: AsyncSession,
        suite: str,
        cases: int,
        model: str,
        judge_model: str,
        tuning: Tuning,
    ) -> int:
        catalogue, settings = CatalogueService(), get_settings()
        _, answer = await catalogue.chat_price(session, model)
        _, judge = await catalogue.chat_price(session, judge_model)
        return run_estimate(
            suite,
            cases,
            answer=answer,
            judge=judge,
            rerank=await catalogue.rerank_price(session, settings.rerank_model),
            top_k=tuning.retrieval_top_k,
            top_n=tuning.rerank_top_n,
            markup=settings.credit_markup_percent,
        )

    async def start(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        suite: Suite,
        judge_model: str,
        config: AgentConfig,
        version_id: UUID,
    ) -> RunInfo:
        require_search_keys()
        # On the caller's session: a second one would need a second connection.
        await check_chat_key(session, judge_model)
        if suite == "agent":
            await check_chat_key(session, config.model)
        if await repository.lock_assistant(session, assistant_id) is None:
            raise NotFoundError("assistant not found")
        # Read again under the lock: publishing may have frozen the version meanwhile.
        if await draft_version_id(session, assistant_id) != version_id:
            raise ConflictError("the assistant was published just now, try again")
        if await repository.active_run(session, assistant_id, suite):
            raise ConflictError("a run is already going")
        cases, quotes = await approved_cases(session, assistant_id, suite)
        if not cases:
            raise ConflictError("approve at least one test case first")
        estimate = await self.estimate(
            session, suite, len(cases), config.model, judge_model, config.tuning
        )
        if await CreditService().available(session, assistant_id) < estimate:
            raise InsufficientCreditError("not enough credit for a run of this size")

        settings = get_settings()
        run = EvalRun(
            tenant_id=tenant_id,
            assistant_id=assistant_id,
            assistant_version_id=version_id,
            suite=suite,
            status="queued",
            test_set_hash=test_set_hash(cases, quotes),
            judge_model=judge_model,
            thresholds={
                "min_cases": settings.eval_min_cases,
                "min_pass_rate": settings.eval_min_pass_rate,
                "max_drop": settings.eval_max_drop,
            },
            config={
                "cases": [str(c.id) for c in cases],
                # each case as it was, so an edit cannot slip into a run under way
                "digests": {str(c.id): case_digest(c, quotes.get(c.id, [])) for c in cases},
                "model": config.model,
                "instructions": config.instructions,
                "tuning": config.tuning.model_dump(),
                "documents": [str(v) for v in await live_version_ids(session, assistant_id)],
                "estimate_nanos": estimate,
            },
        )
        session.add(run)
        await session.flush()
        assert run.id is not None
        await queue_run(session, tenant_id, run.id)
        info = self._info(run, (0, 0, 0))
        await session.commit()
        return info

    async def resume(
        self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID, run_id: UUID
    ) -> RunInfo:
        """Carry on where it stopped. Finished cases are not run or paid for again."""
        await repository.lock_assistant(session, assistant_id)
        run = await repository.run_of(session, assistant_id, run_id)
        if run is None:
            raise NotFoundError("run not found")
        if run.status != "failed":
            raise ConflictError("only a stopped run can be resumed")
        if run.error in CHANGED:
            raise ConflictError("what it was testing has changed, start a new run")
        if await draft_version_id(session, assistant_id) != run.assistant_version_id:
            raise ConflictError("this assistant was published since, start a new run")
        if await repository.active_run(session, assistant_id, run.suite or "agent"):
            raise ConflictError("a run is already going")
        if await repository.rerunning(session, [run_id]):
            raise ConflictError("a case of this run is being run again")
        await CreditService().require_credit(session, assistant_id)
        run.status, run.error, run.finished_at = "queued", None, None
        await queue_run(session, tenant_id, run_id)
        totals = await repository.totals(session, [run_id])
        info = self._info(run, totals.get(run_id, (0, 0, 0)))
        await session.commit()
        return info

    # --- in the worker ---

    async def execute(self, tenant_id: UUID, run_id: UUID) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            run = await session.get(EvalRun, run_id)
            if run is None or run.status in ("completed", "failed"):
                return
            run.status = "running"
            done = {
                r.case_id
                for r in await repository.results_of(session, run_id)
                if r.outcome != "error"
            }
            await session.commit()
        try:
            await self._check_documents(tenant_id, run)
            await self._run_cases(tenant_id, run, done)
            await self.finish(tenant_id, run_id)
        except Stopped as stopped:
            await self.stop(tenant_id, run_id, str(stopped))
        except InsufficientCreditError:
            await self.stop(tenant_id, run_id, "insufficient_credit")
        except Exception as error:  # the type only: it can carry document text
            logger.warning("eval run %s failed: %s", run_id, type(error).__name__)
            await self.stop(tenant_id, run_id, "internal")

    async def _check_documents(self, tenant_id: UUID, run: EvalRun) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            now = {str(v) for v in await live_version_ids(session, run.assistant_id)}
        if now != set(run.config["documents"]):
            raise Stopped("documents_changed")

    async def stop(self, tenant_id: UUID, run_id: UUID, reason: str) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            run = await session.get(EvalRun, run_id)
            if run is None or run.status == "completed":
                return
            run.status, run.error = "failed", reason
            run.finished_at = datetime.now(UTC)
            await session.commit()

    async def _run_cases(self, tenant_id: UUID, run: EvalRun, done: set[UUID]) -> None:
        assert run.id is not None
        judge, chat = await self.judge_for(tenant_id, run)
        errors = 0
        for case_id in (UUID(c) for c in run.config["cases"]):
            if case_id in done:
                continue
            async with self.sessions() as session:
                set_tenant(session, tenant_id)
                case = await repository.case_of(session, run.assistant_id, case_id)
                sources = await repository.sources_of(session, [case_id])
            quotes = [s.quote for s in sources.get(case_id, [])]
            # Removed or edited since the start: a verdict without it would be false.
            if case is None or case_digest(case, quotes) != run.config.get("digests", {}).get(
                str(case_id)
            ):
                raise Stopped("cases_changed")
            result = await self.evaluate(tenant_id, run, case, quotes, judge, chat)
            await self.keep(tenant_id, result)
            errors = errors + 1 if result.outcome == "error" else 0
            if errors >= MAX_ERRORS_IN_A_ROW:
                raise Stopped("cases_failed")

    async def judge_for(self, tenant_id: UUID, run: EvalRun) -> tuple[Judge, MeteredChat]:
        await require_chat_key(self.sessions, run.judge_model)
        chat = await metered_chat(
            self.sessions,
            ledger.Payer(tenant_id, run.assistant_id),
            run.judge_model,
            purpose="judge",
            max_output=JUDGE_OUTPUT,
            effort="low",
            trace_text=get_settings().eval_trace_text,
        )
        return RagasJudge(chat), chat

    async def keep(self, tenant_id: UUID, result: EvalResult) -> None:
        """A result that counts towards its run."""
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            earlier = await session.get(EvalResult, (result.run_id, result.case_id))
            if earlier is not None:  # an error being replaced was still paid for
                result.cost_nanos = (result.cost_nanos or 0) + (earlier.cost_nanos or 0)
            await session.merge(result)
            await session.commit()

    async def evaluate(
        self,
        tenant_id: UUID,
        run: EvalRun,
        case: EvalCase,
        quotes: list[str],
        judge: Judge,
        chat: MeteredChat,
    ) -> EvalResult:
        assert run.id is not None and case.id is not None
        result = EvalResult(
            tenant_id=tenant_id,
            run_id=run.id,
            case_id=case.id,
            case_snapshot={
                "question": case.question,
                "expected": case.expected,
                "reference_answer": case.reference_answer,
                "critical": bool(case.critical),
            },
            outcome="error",
            passed=False,
        )
        started, judged_before = time.monotonic(), chat.spent_nanos
        try:
            if run.suite == "rag":
                await self._retrieval(tenant_id, run, case, quotes, judge, result)
            else:
                await self._agent(tenant_id, run, case, quotes, judge, result, started)
        except InsufficientCreditError:
            raise
        except Exception as error:
            logger.warning("eval case %s failed: %s", case.id, type(error).__name__)
            result.judge_reason = could_not_run(error)
        if result.latency_ms is None:
            result.latency_ms = int((time.monotonic() - started) * 1000)
        result.cost_nanos = (result.cost_nanos or 0) + chat.spent_nanos - judged_before
        return result

    async def _retrieval(
        self,
        tenant_id: UUID,
        run: EvalRun,
        case: EvalCase,
        quotes: list[str],
        judge: Judge,
        result: EvalResult,
    ) -> None:
        tuning = Tuning.model_validate(run.config["tuning"])
        started = time.monotonic()
        found = await self.retrieval.search(
            tenant_id,
            run.assistant_id,
            case.question,
            document_versions=_documents(run),
            top_k=tuning.retrieval_top_k,
            top_n=tuning.rerank_top_n,
        )
        result.cost_nanos = found.cost_nanos  # kept even if judging then fails
        result.latency_ms = int((time.monotonic() - started) * 1000)
        texts = [p.content for p in found.passages]
        result.retrieved = [
            {"chunk_id": str(p.chunk_id), "title": p.title, "page": p.page} for p in found.passages
        ]
        scores: dict[str, float] = {}
        if quotes:
            scores["recall"], scores["mrr"] = recall_and_rank(quotes, texts)
            result.recall_at_k = scores["recall"]
        reference = case.reference_answer or ""
        if texts:
            scores["context_precision"] = await judge.context_precision(
                case.question, reference, texts
            )
            scores["context_recall"] = await judge.context_recall(case.question, reference, texts)
        result.scores = scores
        result.outcome = "answer"
        # The same facts are often written in two places, so a missed quote is not a fail.
        every_quote = scores.get("recall") == 1
        result.passed = every_quote or scores.get("context_recall", 0) >= MIN_RECALL

    async def _agent(
        self,
        tenant_id: UUID,
        run: EvalRun,
        case: EvalCase,
        quotes: list[str],
        judge: Judge,
        result: EvalResult,
        started: float,
    ) -> None:
        config = AgentConfig(
            model=run.config["model"],
            instructions=run.config["instructions"],
            tuning=Tuning.model_validate(run.config["tuning"]),
        )
        reply = await self.agent.answer(
            tenant_id,
            run.assistant_id,
            case.question,
            [],
            config,
            document_versions=_documents(run),
            trace_text=get_settings().eval_trace_text,
        )
        result.cost_nanos = reply.cost_nanos  # kept even if judging then fails
        result.latency_ms = int((time.monotonic() - started) * 1000)
        result.retrieved = [
            {"chunk_id": str(p.chunk_id), "title": p.title, "page": p.page} for p in reply.passages
        ]
        refused = reply.refusal is not None
        result.answer = reply.refusal if refused else reply.text
        result.refusal_correct = refused == (case.expected == "cannot_answer")
        scores: dict[str, float] = {
            "searches": reply.searches,
            "citations": len(reply.citations),
        }
        if quotes:
            texts = [p.content for p in reply.passages]
            result.recall_at_k, _ = recall_and_rank(quotes, texts)
        passed = result.refusal_correct
        if passed and not refused:
            texts = [p.content for p in reply.passages]
            answer = reply.text
            result.answer_correct = await judge.correct(
                case.question, answer, case.reference_answer or ""
            )
            faithfulness = await judge.faithfulness(case.question, answer, texts)
            if faithfulness is not None:
                scores["faithfulness"] = faithfulness
            result.faithful = faithfulness is None or faithfulness >= MIN_FAITHFUL
            passed = result.answer_correct and result.faithful
        result.scores = scores
        result.outcome = "cannot_answer" if refused else "answer"
        result.passed = passed

    async def finish(self, tenant_id: UUID, run_id: UUID) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            run = await session.get(EvalRun, run_id)
            if run is None:
                return
            results = await repository.results_of(session, run_id)
            errors = [r for r in results if r.outcome == "error"]
            if {str(r.case_id) for r in results} != set(run.config["cases"]):
                raise Stopped("cases_changed")
            live = {str(v) for v in await live_version_ids(session, run.assistant_id)}
            if live != set(run.config["documents"]):
                raise Stopped("documents_changed")
            run.finished_at = datetime.now(UTC)
            if errors:
                # Not a verdict on the assistant: resume runs those cases again.
                run.status = "failed"
                run.error = "cases_failed"
                await session.commit()
                return
            marks = [(r.passed, bool(r.case_snapshot["critical"])) for r in results]
            run.status, run.error = "completed", None
            run.case_count = len(marks)
            run.pass_count = sum(passed for passed, _ in marks)
            run.critical_failures = sum(must and not passed for passed, must in marks)
            compared, run.baseline_run_id = await compared_with_published(session, run, results)
            reasons = failures(Gate(**run.thresholds), marks, compared)
            run.gate_passed = not reasons
            run.config = {**run.config, "gate_reasons": reasons}
            # With the verdict, so that nobody reads a finished run that looks unanalysed.
            failed = any(not r.passed for r in results)  # none errored, or it stopped above
            if failed and await session.get(EvalAdvice, (run_id,)) is None:
                session.add(EvalAdvice(tenant_id=tenant_id, run_id=run_id))
            await session.commit()

    # --- reading ---

    def _info(
        self,
        run: EvalRun,
        totals: tuple[int, int, int],
        rerunning: bool = False,
        analysing: bool = False,
    ) -> RunInfo:
        assert run.id is not None and run.created_at is not None
        done, passed, cost = totals
        return RunInfo(
            id=run.id,
            suite=cast(Suite, run.suite),
            status=run.status or "queued",
            error=run.error,
            model=run.config.get("model", ""),
            judge_model=run.judge_model,
            total=len(run.config.get("cases", [])),
            done=done,
            pass_count=passed,
            critical_failures=run.critical_failures or 0,
            gate_passed=run.gate_passed,
            gate_reasons=run.config.get("gate_reasons", []),
            cost_nanos=cost,
            estimate_nanos=run.config.get("estimate_nanos", 0),
            created_at=run.created_at,
            rerunning=rerunning,
            analysing=analysing,
        )

    async def runs(self, session: AsyncSession, assistant_id: UUID, suite: Suite) -> list[RunInfo]:
        runs = await repository.runs_of(session, assistant_id, suite)
        ids = [r.id for r in runs if r.id]
        totals = await repository.totals(session, ids)
        busy = await repository.rerunning(session, ids)
        thinking = await repository.analysing(session, ids)
        return [
            self._info(r, totals.get(r.id, (0, 0, 0)), r.id in busy, r.id in thinking) for r in runs
        ]

    async def run(self, session: AsyncSession, assistant_id: UUID, run_id: UUID) -> RunDetail:
        run = await repository.run_of(session, assistant_id, run_id)
        if run is None:
            raise NotFoundError("run not found")
        totals = await repository.totals(session, [run_id])
        order = {case: i for i, case in enumerate(run.config.get("cases", []))}
        results = sorted(
            await repository.results_of(session, run_id),
            key=lambda r: order.get(str(r.case_id), 0),
        )
        thinking = await repository.analysing(session, [run_id])
        info = self._info(run, totals.get(run_id, (0, 0, 0)), analysing=run_id in thinking)
        return RunDetail(
            **info.model_dump(),
            results=[
                ResultInfo(
                    case_id=r.case_id,
                    question=r.case_snapshot["question"],
                    expected=cast(Expected, r.case_snapshot["expected"]),
                    reference_answer=r.case_snapshot["reference_answer"],
                    critical=r.case_snapshot["critical"],
                    outcome=r.outcome,
                    answer=r.answer,
                    passed=r.passed,
                    scores=r.scores,
                    retrieved=r.retrieved,
                    judge_reason=r.judge_reason,
                    latency_ms=r.latency_ms,
                    cost_nanos=r.cost_nanos,
                    human_agrees=r.human_agrees,
                    cause=cause(run.suite or "agent", r),
                )
                for r in results
            ],
        )

    async def label(
        self,
        session: AsyncSession,
        assistant_id: UUID,
        run_id: UUID,
        case_id: UUID,
        agrees: bool | None,
    ) -> None:
        if await repository.run_of(session, assistant_id, run_id) is None:
            raise NotFoundError("run not found")
        result = await session.get(EvalResult, (run_id, case_id))
        if result is None:
            raise NotFoundError("result not found")
        result.human_agrees = agrees
        await session.commit()

    async def agreement(self, session: AsyncSession, assistant_id: UUID, suite: Suite) -> Agreement:
        labelled, agreed = await repository.agreement(session, assistant_id, suite)
        return Agreement(labelled=labelled, agreed=agreed)
