from fastapi import APIRouter

from auth.dependencies import CurrentUserDep
from catalogue.dependencies import CatalogueServiceDep
from catalogue.schemas import ModelInfo
from database.dependencies import SessionDep

router = APIRouter(prefix="/v1/models", tags=["models"])


@router.get("")
async def list_models(
    _user: CurrentUserDep, session: SessionDep, service: CatalogueServiceDep
) -> list[ModelInfo]:
    """The same list for everyone who is signed in: it belongs to no account."""
    return await service.list_models(session)
