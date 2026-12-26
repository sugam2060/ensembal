"""Searching an assistant's documents, to see what it would be given to answer from."""

from dataclasses import asdict

from fastapi import APIRouter

from auth.dependencies import EditorAccess
from search.dependencies import SearchServiceDep
from search.schemas import PassageInfo, SearchRequest, SearchResponse

router = APIRouter(
    prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/search", tags=["search"]
)


@router.post("")
async def search_documents(
    data: SearchRequest, access: EditorAccess, service: SearchServiceDep
) -> SearchResponse:
    """Spends the assistant's credit, so it is for those who may edit it."""
    await service.release(access.session)
    found = await service.search(access.tenant_id, access.assistant_id, data.question)
    return SearchResponse(
        passages=[PassageInfo.model_validate(asdict(p)) for p in found.passages],
        cost_nanos=found.cost_nanos,
        credit_nanos=service.credit_nanos(),
    )
