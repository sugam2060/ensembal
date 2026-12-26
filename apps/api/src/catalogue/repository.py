from collections.abc import Sequence

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import AiModel


async def active_models(session: AsyncSession) -> Sequence[AiModel]:
    """Chat models, by provider, cheapest first."""
    query = (
        select(AiModel)
        .where(col(AiModel.is_active).is_(True), col(AiModel.kind) == "chat")
        .order_by(AiModel.provider, col(AiModel.input_nanos_per_token))
    )
    return (await session.exec(query)).all()


async def find_model(session: AsyncSession, model_id: str) -> AiModel | None:
    return await session.get(AiModel, model_id)
