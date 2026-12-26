from typing import Annotated

from fastapi import Depends

from assistant.service import AgentService
from database.db_engine import get_session_factory
from retrieval.service import RetrievalService


def agent_service() -> AgentService:
    sessions = get_session_factory()
    return AgentService(sessions, RetrievalService(sessions))


AgentServiceDep = Annotated[AgentService, Depends(agent_service)]
