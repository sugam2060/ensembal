from sqlmodel.ext.asyncio.session import AsyncSession

from billing.money import Price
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
        await self._chat_model(session, model_id)

    async def chat_price(self, session: AsyncSession, model_id: str) -> tuple[str, Price]:
        """Who serves the model, and what it charges."""
        model = await self._chat_model(session, model_id)
        return model.provider, Price(
            input=model.input_nanos_per_token,
            output=model.output_nanos_per_token,
            cached_input=model.cached_input_nanos_per_token,
            cache_write=model.cache_write_nanos_per_token,
            long_over=model.long_context_over_tokens,
            long_input=model.long_input_nanos_per_token,
            long_output=model.long_output_nanos_per_token,
        )

    async def embedding_price(self, session: AsyncSession, model_id: str) -> Price:
        return await self._input_only_price(session, model_id, "embedding")

    async def rerank_price(self, session: AsyncSession, model_id: str) -> Price:
        return await self._input_only_price(session, model_id, "rerank")

    async def _input_only_price(self, session: AsyncSession, model_id: str, kind: str) -> Price:
        model = await find_model(session, model_id)
        if model is None or not model.is_active or model.kind != kind:
            raise InvalidInputError(f"unknown {kind} model")
        rate = model.input_nanos_per_token
        return Price(input=rate, output=0, cached_input=rate, cache_write=rate)

    async def _chat_model(self, session: AsyncSession, model_id: str) -> AiModel:
        model = await find_model(session, model_id)
        if model is None or not model.is_active or model.kind != "chat":
            raise InvalidInputError("unknown model")
        return model
