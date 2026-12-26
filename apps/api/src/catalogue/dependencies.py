from typing import Annotated

from fastapi import Depends

from catalogue.service import CatalogueService


def get_catalogue_service() -> CatalogueService:
    return CatalogueService()


CatalogueServiceDep = Annotated[CatalogueService, Depends(get_catalogue_service)]
