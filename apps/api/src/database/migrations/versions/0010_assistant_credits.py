"""Credit is allocated to assistants, and the catalogue gets every price a charge needs.

Cache prices are the standard rates published on 26 December 2026: cache reads and
5-minute (Anthropic) or 30-minute (OpenAI) writes. OpenAI bills writes too.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | None = None
depends_on: str | None = None

# tests/test_schema.py fails if a table with tenant_id is missing from such a list.
TENANT_TABLES = ("assistant_credits", "credit_transfers")

# model: (cached input, cache write), nano-USD per token
CACHE_PRICES = {
    "claude-haiku-5-5": (10, 125),
    "claude-sonnet-5-6": (100, 2_500),
    "claude-opus-5-6": (200, 5_000),
    "claude-fable-5-2": (200, 10_000),
    "gpt-6-luna": (10, 125),
    "gpt-6.1-terra": (50, 1_250),
    "gpt-6.2-sol": (100, 2_500),
    "gpt-6.3-astra": (400, 10_000),
}

# id, provider, name, kind, price per token
PLATFORM_MODELS = (
    ("text-embedding-3-small", "openai", "OpenAI embedding 3 small", "embedding", 20),
    ("text-embedding-3-large", "openai", "OpenAI embedding 3 large", "embedding", 130),
    ("rerank-3", "voyage", "Voyage rerank 3", "rerank", 50),
)

PURPOSES = "'rewrite', 'answer', 'judge', 'case_generation', 'embedding'"

# A deleted assistant gives its credit back to the organization. Not while a call
# is running: its cost would have nowhere to go.
RETURN_CREDIT = """
    CREATE FUNCTION return_assistant_credit() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.held_nanos > 0 THEN
            RAISE EXCEPTION 'assistant % has calls in progress', OLD.assistant_id;
        END IF;
        UPDATE credit_accounts SET allocated_nanos = allocated_nanos - OLD.balance_nanos
         WHERE tenant_id = OLD.tenant_id;
        RETURN OLD;
    END $$
"""


def money(name: str) -> "sa.Column[int]":
    return sa.Column(name, sa.BigInteger(), server_default=sa.text("0"), nullable=False)


def created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def price_models() -> None:
    op.add_column(
        "ai_models", sa.Column("kind", sa.Text(), server_default=sa.text("'chat'"), nullable=False)
    )
    op.add_column("ai_models", sa.Column("cached_input_nanos_per_token", sa.BigInteger()))
    op.add_column("ai_models", sa.Column("cache_write_nanos_per_token", sa.BigInteger()))
    for model, (cached, write) in CACHE_PRICES.items():
        op.execute(
            f"UPDATE ai_models SET cached_input_nanos_per_token = {cached}, "
            f"cache_write_nanos_per_token = {write} WHERE model_id = '{model}'"
        )
    # 0009 passed finished names through the naming convention, which doubled them.
    for check in ("provider", "prices", "long_context"):
        op.execute(
            f"ALTER TABLE ai_models RENAME CONSTRAINT ai_models_ai_models_{check}_check_check "
            f"TO ai_models_{check}_check"
        )
    op.drop_constraint(op.f("ai_models_provider_check"), "ai_models")
    op.drop_constraint(op.f("ai_models_prices_check"), "ai_models")
    op.create_check_constraint(
        op.f("ai_models_provider_check"),
        "ai_models",
        "provider IN ('anthropic', 'openai', 'voyage')",
    )
    op.create_check_constraint(
        op.f("ai_models_kind_check"), "ai_models", "kind IN ('chat', 'embedding', 'rerank')"
    )
    for model, provider, name, kind, price in PLATFORM_MODELS:
        op.execute(
            "INSERT INTO ai_models (model_id, provider, display_name, kind, "
            "input_nanos_per_token, output_nanos_per_token, cached_input_nanos_per_token, "
            f"cache_write_nanos_per_token) VALUES ('{model}', '{provider}', '{name}', "
            f"'{kind}', {price}, 0, {price}, {price})"
        )
    op.alter_column("ai_models", "cached_input_nanos_per_token", nullable=False)
    op.alter_column("ai_models", "cache_write_nanos_per_token", nullable=False)
    op.create_check_constraint(
        op.f("ai_models_prices_check"),
        "ai_models",
        "input_nanos_per_token > 0 AND output_nanos_per_token >= 0 "
        "AND cached_input_nanos_per_token > 0 AND cache_write_nanos_per_token > 0",
    )


def create_wallets() -> None:
    op.create_table(
        "assistant_credits",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        money("balance_nanos"),
        money("held_nanos"),
        sa.Column("widget_daily_limit_nanos", sa.BigInteger()),
        sa.Column(
            "widget_day",
            sa.Date(),
            server_default=sa.text("(now() AT TIME ZONE 'utc')::date"),
            nullable=False,
        ),
        money("widget_day_nanos"),
        sa.PrimaryKeyConstraint("tenant_id", "assistant_id", name="assistant_credits_pkey"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name="assistant_credits_tenant_id_assistant_id_fkey",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("held_nanos >= 0", name=op.f("assistant_credits_held_check")),
        sa.CheckConstraint(
            "widget_daily_limit_nanos >= 0", name=op.f("assistant_credits_daily_limit_check")
        ),
        sa.CheckConstraint("widget_day_nanos >= 0", name=op.f("assistant_credits_day_nanos_check")),
    )
    op.create_table(
        "credit_transfers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid()),
        sa.Column("amount_nanos", sa.BigInteger(), nullable=False),
        sa.Column("actor_id", sa.Text(), nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="credit_transfers_pkey"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="credit_transfers_tenant_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name="credit_transfers_assistant_fkey",
            ondelete="SET NULL (assistant_id)",
        ),
        sa.CheckConstraint("amount_nanos <> 0", name=op.f("credit_transfers_amount_check")),
    )
    op.create_index(
        "credit_transfers_recent_idx", "credit_transfers", ["tenant_id", sa.text("created_at DESC")]
    )


def change_accounts_and_reservations() -> None:
    op.add_column("credit_accounts", money("allocated_nanos"))
    for column in ("reserved_nanos", "widget_daily_limit_nanos", "widget_day", "widget_day_nanos"):
        op.drop_column("credit_accounts", column)  # its constraints and grants go with it
    op.create_check_constraint(
        op.f("credit_accounts_allocated_check"),
        "credit_accounts",
        "allocated_nanos <= balance_nanos",
    )
    op.add_column("credit_reservations", sa.Column("assistant_id", sa.Uuid()))
    op.add_column("credit_reservations", sa.Column("cached_input_tokens", sa.Integer()))
    op.add_column("credit_reservations", sa.Column("cache_write_tokens", sa.Integer()))
    op.add_column("credit_reservations", sa.Column("price", postgresql.JSONB()))
    op.create_foreign_key(
        "credit_reservations_assistant_fkey",
        "credit_reservations",
        "assistants",
        ["tenant_id", "assistant_id"],
        ["tenant_id", "id"],
        ondelete="SET NULL (assistant_id)",
    )
    op.create_index(
        "credit_reservations_assistant_idx", "credit_reservations", ["tenant_id", "assistant_id"]
    )
    op.drop_constraint(op.f("credit_reservations_purpose_check"), "credit_reservations")
    op.create_check_constraint(
        op.f("credit_reservations_purpose_check"),
        "credit_reservations",
        f"purpose IN ({PURPOSES}, 'caption', 'rerank')",
    )


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    price_models()
    create_wallets()
    change_accounts_and_reservations()
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id())"
        )
        op.execute(f"GRANT SELECT, INSERT ON {table} TO app_rw")
    op.execute(
        "GRANT UPDATE (balance_nanos, held_nanos, widget_daily_limit_nanos, widget_day, "
        "widget_day_nanos) ON assistant_credits TO app_rw"
    )
    op.execute("GRANT UPDATE (allocated_nanos) ON credit_accounts TO app_rw")
    op.execute(RETURN_CREDIT)
    op.execute(
        "CREATE TRIGGER assistant_credits_returned BEFORE DELETE ON assistant_credits "
        "FOR EACH ROW EXECUTE FUNCTION return_assistant_credit()"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    """Allocations are lost: the money stays with the organization."""
    op.drop_table("credit_transfers")
    op.drop_table("assistant_credits")
    op.execute("DROP FUNCTION return_assistant_credit()")
    op.drop_constraint(op.f("credit_reservations_purpose_check"), "credit_reservations")
    op.execute("DELETE FROM credit_reservations WHERE purpose IN ('caption', 'rerank')")
    op.create_check_constraint(
        op.f("credit_reservations_purpose_check"), "credit_reservations", f"purpose IN ({PURPOSES})"
    )
    op.drop_index("credit_reservations_assistant_idx", "credit_reservations")
    op.drop_constraint("credit_reservations_assistant_fkey", "credit_reservations")
    for column in ("assistant_id", "cached_input_tokens", "cache_write_tokens", "price"):
        op.drop_column("credit_reservations", column)
    op.drop_constraint(op.f("credit_accounts_allocated_check"), "credit_accounts")
    op.drop_column("credit_accounts", "allocated_nanos")
    op.add_column("credit_accounts", money("reserved_nanos"))
    op.add_column("credit_accounts", sa.Column("widget_daily_limit_nanos", sa.BigInteger()))
    op.add_column(
        "credit_accounts",
        sa.Column(
            "widget_day",
            sa.Date(),
            server_default=sa.text("(now() AT TIME ZONE 'utc')::date"),
            nullable=False,
        ),
    )
    op.add_column("credit_accounts", money("widget_day_nanos"))
    for column, check in (
        ("reserved_nanos", "reserved"),
        ("widget_daily_limit_nanos", "daily_limit"),
        ("widget_day_nanos", "day_nanos"),
    ):
        op.create_check_constraint(
            op.f(f"credit_accounts_{check}_check"), "credit_accounts", f"{column} >= 0"
        )
    op.execute("GRANT INSERT (widget_daily_limit_nanos) ON credit_accounts TO app_rw")
    op.execute(
        "GRANT UPDATE (reserved_nanos, widget_daily_limit_nanos, widget_day, widget_day_nanos) "
        "ON credit_accounts TO app_rw"
    )
    op.execute("DELETE FROM ai_models WHERE kind <> 'chat'")
    op.drop_constraint(op.f("ai_models_prices_check"), "ai_models")
    op.drop_constraint(op.f("ai_models_kind_check"), "ai_models")
    op.drop_constraint(op.f("ai_models_provider_check"), "ai_models")
    for column in ("kind", "cached_input_nanos_per_token", "cache_write_nanos_per_token"):
        op.drop_column("ai_models", column)
    op.create_check_constraint(
        op.f("ai_models_provider_check"), "ai_models", "provider IN ('anthropic', 'openai')"
    )
    op.create_check_constraint(
        op.f("ai_models_prices_check"),
        "ai_models",
        "input_nanos_per_token > 0 AND output_nanos_per_token > 0",
    )
    for check in ("provider", "prices", "long_context"):
        op.execute(
            f"ALTER TABLE ai_models RENAME CONSTRAINT ai_models_{check}_check "
            f"TO ai_models_ai_models_{check}_check_check"
        )
