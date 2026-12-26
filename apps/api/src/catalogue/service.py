from sqlmodel.ext.asyncio.session import AsyncSession

from catalogue.repository import active_models, find_model
from catalogue.schemas import LongContextPrice, ModelInfo
from core.errors import InvalidInputError
from database.schema import AiModel


def info(model: AiModel) -> ModelInfo:
    long_context = None
    if model.long_context_over_tokens is not None:
        long_context = LongContextPrice.model_validate(
            {
                "over_tokens": model.long_context_over_tokens,
                "input_nanos_per_token": model.long_input_nanos_per_token,
                "output_nanos_per_token": model.long_output_nanos_per_token,
            }
        )
    return ModelInfo.model_validate(
        {
            "model_id": model.model_id,
            "provider": model.provider,
            "display_name": model.display_name,
            "input_nanos_per_token": model.input_nanos_per_token,
            "output_nanos_per_token": model.output_nanos_per_token,
            "long_context": long_context,
        }
    )


class CatalogueService:
    async def list_models(self, session: AsyncSession) -> list[ModelInfo]:
        return [info(model) for model in await active_models(session)]

    async def require_active(self, session: AsyncSession, model_id: str) -> None:
        model = await find_model(session, model_id)
        if model is None or not model.is_active:
            raise InvalidInputError("unknown model")
