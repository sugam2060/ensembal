from typing import Annotated

from fastapi import Depends

from publishing.service import PublishingService


def publishing_service() -> PublishingService:
    return PublishingService()


PublishingServiceDep = Annotated[PublishingService, Depends(publishing_service)]
