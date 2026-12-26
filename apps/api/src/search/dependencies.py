from typing import Annotated

from fastapi import Depends

from database.db_engine import get_session_factory
from retrieval.service import RetrievalService
from search.service import SearchService


def search_service() -> SearchService:
    return SearchService(RetrievalService(get_session_factory()))


SearchServiceDep = Annotated[SearchService, Depends(search_service)]
