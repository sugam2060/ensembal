"""The models an assistant can use, and what they cost.

One list for every account, so no tenant_id and no RLS. The app may only read it;
models and prices change through migrations.
"""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Integer, Text
from sqlmodel import Field, SQLModel

from database.schema.base import db_default, text_field


class AiModel(SQLModel, table=True):
    __tablename__ = "ai_models"
    __table_args__ = (
        CheckConstraint("provider IN ('anthropic', 'openai', 'voyage')", name="provider"),
        CheckConstraint("kind IN ('chat', 'embedding', 'rerank')", name="kind"),
        CheckConstraint(
            "input_nanos_per_token > 0 AND output_nanos_per_token >= 0 "
            "AND cached_input_nanos_per_token > 0 AND cache_write_nanos_per_token > 0",
            name="prices",
        ),
        CheckConstraint(
            "num_nulls(long_context_over_tokens, long_input_nanos_per_token, "
            "long_output_nanos_per_token) IN (0, 3)",
            name="long_context",
        ),
    )

    # The provider's own id, passed unchanged to ChatAnthropic or ChatOpenAI.
    model_id: str = text_field(primary_key=True)
    provider: str = text_field()
    display_name: str = text_field()
    # Assistants choose among chat models; the others are used by the platform.
    kind: str | None = db_default("'chat'", Text)
    # Nano-USD per token: $1 per million tokens is 1000.
    input_nanos_per_token: int = Field(sa_type=BigInteger)
    output_nanos_per_token: int = Field(sa_type=BigInteger)
    cached_input_nanos_per_token: int = Field(sa_type=BigInteger)
    cache_write_nanos_per_token: int = Field(sa_type=BigInteger)
    # Some models charge more for the whole request once the prompt passes a size.
    long_context_over_tokens: int | None = Field(default=None, sa_type=Integer)
    long_input_nanos_per_token: int | None = Field(default=None, sa_type=BigInteger)
    long_output_nanos_per_token: int | None = Field(default=None, sa_type=BigInteger)
    # Retired models stay, because old versions point at them.
    is_active: bool | None = db_default("true", Boolean)
