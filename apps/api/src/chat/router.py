"""Trying a draft out. Nothing is stored: visitors' conversations come with the widget."""

from fastapi import APIRouter

from assistant import memory
from assistant.schemas import AgentConfig, Turn
from auth.dependencies import EditorAccess
from chat.dependencies import AgentServiceDep
from chat.schemas import ChatRequest, ChatResponse, PassageInfo
from core.config import get_settings
from workspaces.service import draft_settings

router = APIRouter(prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/chat", tags=["chat"])


@router.post("")
async def test_chat(
    data: ChatRequest, access: EditorAccess, service: AgentServiceDep
) -> ChatResponse:
    """Spends the assistant's credit, so it is for those who may edit it."""
    draft = await draft_settings(access.session, access.assistant_id)
    await access.session.commit()  # no transaction may stay open while a model runs
    reply = await service.answer(
        access.tenant_id,
        access.assistant_id,
        data.question,
        memory.recent([Turn(t.role, t.text) for t in data.history]),
        AgentConfig(draft.model, draft.instructions, draft.tuning),
    )
    return ChatResponse(
        text=reply.text,
        refusal=reply.refusal,
        passages=[
            PassageInfo(chunk_id=p.chunk_id, title=p.title, page=p.page, content=p.content)
            for p in reply.passages
        ],
        searches=reply.searches,
        cost_nanos=reply.cost_nanos,
        credit_nanos=get_settings().credit_nanos,
    )
