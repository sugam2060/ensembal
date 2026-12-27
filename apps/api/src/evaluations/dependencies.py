from typing import Annotated

from fastapi import Depends

from database.db_engine import get_session_factory
from evals.advisor import AdviceService
from evals.cases import CaseService
from evals.generator import GeneratorService
from evals.reruns import RerunService
from evals.runner import RunService
from evals.tasks import advice_service, rerun_service, run_service
from retrieval.service import RetrievalService


def case_service() -> CaseService:
    return CaseService()


def generator_service() -> GeneratorService:
    sessions = get_session_factory()
    return GeneratorService(sessions, RetrievalService(sessions))


def runs() -> RunService:
    return run_service(get_session_factory())


def reruns() -> RerunService:
    return rerun_service(get_session_factory())


def advice() -> AdviceService:
    return advice_service(get_session_factory())


CaseServiceDep = Annotated[CaseService, Depends(case_service)]
GeneratorServiceDep = Annotated[GeneratorService, Depends(generator_service)]
RunServiceDep = Annotated[RunService, Depends(runs)]
RerunServiceDep = Annotated[RerunService, Depends(reruns)]
AdviceServiceDep = Annotated[AdviceService, Depends(advice)]
