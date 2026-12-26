from typing import Annotated

from fastapi import Depends

from billing.service import CreditService
from core.config import get_settings
from core.storage import get_storage
from ingestion.service import IngestionService


def ingestion_service() -> IngestionService:
    return IngestionService(get_storage(get_settings()), CreditService())


IngestionServiceDep = Annotated[IngestionService, Depends(ingestion_service)]
