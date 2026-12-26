"""The global model catalogue, and versions may only name a model in it.

Prices are the providers' standard API rates as published on 26 December 2026:
platform.claude.com/docs/en/about-claude/pricing and
developers.openai.com/api/docs/pricing. A price change is a new migration.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None

COLUMNS = (
    "model_id",
    "provider",
    "display_name",
    "input_nanos_per_token",
    "output_nanos_per_token",
    "long_context_over_tokens",
    "long_input_nanos_per_token",
    "long_output_nanos_per_token",
)

# Nano-USD per token: 1000 is $1 per million tokens.
MODELS = (
    ("claude-haiku-5-5", "anthropic", "Claude Haiku 5.5", 100, 500, 100_000, 500, 2_500),
    ("claude-sonnet-5-6", "anthropic", "Claude Sonnet 5.6", 2_000, 10_000, None, None, None),
    ("claude-opus-5-6", "anthropic", "Claude Opus 5.6", 4_000, 20_000, None, None, None),
    ("claude-fable-5-2", "anthropic", "Claude Fable 5.2", 8_000, 40_000, None, None, None),
    ("gpt-6-luna", "openai", "GPT-6 Luna", 100, 500, 272_000, 200, 750),
    ("gpt-6.1-terra", "openai", "GPT-6.1 Terra", 1_000, 5_000, 272_000, 2_000, 7_500),
    ("gpt-6.2-sol", "openai", "GPT-6.2 Sol", 2_000, 10_000, 272_000, 4_000, 15_000),
    ("gpt-6.3-astra", "openai", "GPT-6.3 Astra", 8_000, 40_000, 272_000, 16_000, 60_000),
)


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    table = op.create_table(
        "ai_models",
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("input_nanos_per_token", sa.BigInteger(), nullable=False),
        sa.Column("output_nanos_per_token", sa.BigInteger(), nullable=False),
        sa.Column("long_context_over_tokens", sa.Integer(), nullable=True),
        sa.Column("long_input_nanos_per_token", sa.BigInteger(), nullable=True),
        sa.Column("long_output_nanos_per_token", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("model_id", name="ai_models_pkey"),
        sa.CheckConstraint("provider IN ('anthropic', 'openai')", name="ai_models_provider_check"),
        sa.CheckConstraint(
            "input_nanos_per_token > 0 AND output_nanos_per_token > 0",
            name="ai_models_prices_check",
        ),
        sa.CheckConstraint(
            "num_nulls(long_context_over_tokens, long_input_nanos_per_token, "
            "long_output_nanos_per_token) IN (0, 3)",
            name="ai_models_long_context_check",
        ),
    )
    op.bulk_insert(table, [dict(zip(COLUMNS, row, strict=True)) for row in MODELS])
    op.create_foreign_key(
        "assistant_versions_model_fkey",
        "assistant_versions",
        "ai_models",
        ["model"],
        ["model_id"],
    )
    op.execute("GRANT SELECT ON ai_models TO app_rw, app_worker, app_operator")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.drop_constraint("assistant_versions_model_fkey", "assistant_versions")
    op.drop_table("ai_models")
