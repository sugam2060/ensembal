"""Viewers read cases and runs. Editors change them, and anything that spends credit."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from assistant.schemas import AgentConfig
from auth.dependencies import EditorAccess, ViewerAccess
from billing.service import CreditService
from catalogue.service import CatalogueService
from core.config import get_settings
from core.errors import ConflictError
from evals.estimate import generation_estimate
from evals.schemas import (
    MAX_CASES,
    AdviceInfo,
    Agreement,
    CaseInfo,
    Generated,
    RerunInfo,
    RunDetail,
    RunInfo,
    Suggestion,
    Suite,
)
from evaluations.dependencies import (
    AdviceServiceDep,
    CaseServiceDep,
    GeneratorServiceDep,
    RerunServiceDep,
    RunServiceDep,
)
from evaluations.schemas import (
    ApplyRequest,
    Approved,
    ApproveRequest,
    CaseList,
    CaseRequest,
    Estimate,
    GenerateRequest,
    ImproveRequest,
    LabelRequest,
    RunRequest,
)
from workspaces.service import draft_settings, draft_version_id

router = APIRouter(prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/evals", tags=["evals"])


@router.get("/cases")
async def list_cases(suite: Suite, access: ViewerAccess, service: CaseServiceDep) -> CaseList:
    return CaseList(cases=await service.list(access.session, access.assistant_id, suite))


@router.post("/cases", status_code=status.HTTP_201_CREATED)
async def create_case(data: CaseRequest, access: EditorAccess, service: CaseServiceDep) -> CaseInfo:
    return await service.create(
        access.session, access.tenant_id, access.assistant_id, data, access.user.id
    )


@router.post("/cases/approve")
async def approve_cases(
    data: ApproveRequest, access: EditorAccess, service: CaseServiceDep
) -> Approved:
    approved = await service.approve(
        access.session, access.assistant_id, data.case_ids, access.user.id
    )
    return Approved(approved=approved)


@router.post("/cases/generate")
async def generate_cases(
    data: GenerateRequest, access: EditorAccess, service: GeneratorServiceDep
) -> Generated:
    """One model call's worth of drafts; ask again for more, up to the limit."""
    model = data.model or (await draft_settings(access.session, access.assistant_id)).model
    await access.session.commit()  # no transaction may stay open while a model runs
    return await service.generate(
        access.tenant_id, access.assistant_id, data.suite, data.count, model
    )


@router.post("/cases/improve")
async def improve_case(
    data: ImproveRequest, access: EditorAccess, service: GeneratorServiceDep
) -> Suggestion:
    draft = await draft_settings(access.session, access.assistant_id)
    await access.session.commit()
    return await service.improve(
        access.tenant_id,
        access.assistant_id,
        data,
        data.model or draft.model,
        top_k=draft.tuning.retrieval_top_k,
        top_n=draft.tuning.rerank_top_n,
    )


@router.put("/cases/{case_id}")
async def update_case(
    case_id: UUID, data: CaseRequest, access: EditorAccess, service: CaseServiceDep
) -> CaseInfo:
    return await service.update(access.session, access.assistant_id, case_id, data)


@router.delete("/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_case(case_id: UUID, access: EditorAccess, service: CaseServiceDep) -> None:
    await service.archive(access.session, access.assistant_id, case_id)


@router.get("/estimate")
async def estimate(
    suite: Suite,
    access: ViewerAccess,
    cases: CaseServiceDep,
    service: RunServiceDep,
    model: str | None = None,
    judge_model: str | None = None,
    generate: Annotated[int, Query(ge=1, le=MAX_CASES)] = 10,
) -> Estimate:
    draft = await draft_settings(access.session, access.assistant_id)
    model = model or draft.model
    judge = judge_model or draft.model
    approved = sum(
        c.status == "approved" for c in await cases.list(access.session, access.assistant_id, suite)
    )
    catalogue = CatalogueService()
    _, price = await catalogue.chat_price(access.session, model)
    settings = get_settings()
    return Estimate(
        model=model,
        judge_model=judge,
        cases=approved,
        run_nanos=await service.estimate(
            access.session, suite, approved, draft.model, judge, draft.tuning
        ),
        generation_nanos=generation_estimate(price, generate, settings.credit_markup_percent),
        available_nanos=await CreditService().available(access.session, access.assistant_id),
        credit_nanos=settings.credit_nanos,
    )


@router.get("/agreement")
async def agreement(suite: Suite, access: ViewerAccess, service: RunServiceDep) -> Agreement:
    return await service.agreement(access.session, access.assistant_id, suite)


@router.get("/runs")
async def list_runs(suite: Suite, access: ViewerAccess, service: RunServiceDep) -> list[RunInfo]:
    return await service.runs(access.session, access.assistant_id, suite)


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def start_run(data: RunRequest, access: EditorAccess, service: RunServiceDep) -> RunInfo:
    draft = await draft_settings(access.session, access.assistant_id)
    version = await draft_version_id(access.session, access.assistant_id)
    if version is None:
        raise ConflictError("this assistant has no draft")
    return await service.start(
        access.session,
        access.tenant_id,
        access.assistant_id,
        data.suite,
        data.judge_model or draft.model,
        AgentConfig(draft.model, draft.instructions, draft.tuning),
        version,
    )


@router.get("/runs/{run_id}")
async def get_run(
    run_id: UUID, access: ViewerAccess, service: RerunServiceDep, advice: AdviceServiceDep
) -> RunDetail:
    detail = await service.detail(access.session, access.assistant_id, run_id)
    return await advice.describe(access.session, access.assistant_id, detail)


@router.post("/runs/{run_id}/advice", status_code=status.HTTP_201_CREATED)
async def analyse_run(run_id: UUID, access: EditorAccess, service: AdviceServiceDep) -> AdviceInfo:
    return await service.request(access.session, access.tenant_id, access.assistant_id, run_id)


@router.post("/runs/{run_id}/advice/apply")
async def apply_advice(
    run_id: UUID, data: ApplyRequest, access: EditorAccess, service: AdviceServiceDep
) -> AdviceInfo:
    """Changes the draft only, then tries the failed cases. Publishing still needs a run."""
    return await service.apply(
        access.session,
        access.tenant_id,
        access.assistant_id,
        run_id,
        data.instructions,
        data.tuning,
    )


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: UUID, access: EditorAccess, service: RunServiceDep) -> RunInfo:
    return await service.resume(access.session, access.tenant_id, access.assistant_id, run_id)


@router.post("/runs/{run_id}/cases/{case_id}/rerun", status_code=status.HTTP_201_CREATED)
async def rerun_case(
    run_id: UUID, case_id: UUID, access: EditorAccess, service: RerunServiceDep
) -> RerunInfo:
    """One failed or unrun case. The service decides whether it counts, not the caller."""
    return await service.request(
        access.session, access.tenant_id, access.assistant_id, run_id, case_id
    )


@router.put("/runs/{run_id}/results/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
async def label_result(
    run_id: UUID,
    case_id: UUID,
    data: LabelRequest,
    access: EditorAccess,
    service: RunServiceDep,
) -> None:
    await service.label(access.session, access.assistant_id, run_id, case_id, data.agrees)
