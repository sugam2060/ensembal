"""Tables and indexes, as defined in database/schema.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("SET ROLE app_owner")  # app_owner owns the tables
    op.create_table(
        "rate_limits",
        sa.Column("bucket", sa.Text(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hits", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.PrimaryKeyConstraint("bucket", "window_start", name=op.f("rate_limits_pkey")),
        prefixes=["UNLOGGED"],
    )
    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "conversation_retention_days",
            sa.Integer(),
            server_default=sa.text("30"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "conversation_retention_days BETWEEN 1 AND 365", name=op.f("tenants_retention_check")
        ),
        sa.CheckConstraint("length(name) BETWEEN 1 AND 200", name=op.f("tenants_name_check")),
        sa.PrimaryKeyConstraint("id", name=op.f("tenants_pkey")),
    )
    op.create_table(
        "assistants",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("published_version_id", sa.Uuid(), nullable=True),
        sa.Column("greeting", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "theme",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("position", sa.Text(), server_default=sa.text("'right'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("position IN ('left', 'right')", name=op.f("assistants_position_check")),
        sa.CheckConstraint("length(greeting) <= 500", name=op.f("assistants_greeting_check")),
        sa.CheckConstraint("length(name) BETWEEN 1 AND 200", name=op.f("assistants_name_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("assistants_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("assistants_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("assistants_tenant_id_id_key")),
    )
    op.create_table(
        "credit_accounts",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("balance_nanos", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("reserved_nanos", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("widget_daily_limit_nanos", sa.BigInteger(), nullable=True),
        sa.Column(
            "widget_day",
            sa.Date(),
            server_default=sa.text("(now() AT TIME ZONE 'utc')::date"),
            nullable=False,
        ),
        sa.Column("widget_day_nanos", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("reserved_nanos >= 0", name=op.f("credit_accounts_reserved_check")),
        sa.CheckConstraint(
            "widget_daily_limit_nanos >= 0", name=op.f("credit_accounts_daily_limit_check")
        ),
        sa.CheckConstraint("widget_day_nanos >= 0", name=op.f("credit_accounts_day_nanos_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("credit_accounts_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", name=op.f("credit_accounts_pkey")),
    )
    op.create_table(
        "credit_purchases",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("amount_nanos", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("granted_by", sa.Text(), server_default=sa.text("session_user"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount_nanos > 0", name=op.f("credit_purchases_amount_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("credit_purchases_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("credit_purchases_pkey")),
    )
    op.create_index(
        "credit_purchases_recent_idx",
        "credit_purchases",
        ["tenant_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "credit_reservations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("from_widget", sa.Boolean(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'held'"), nullable=False),
        sa.Column("held_nanos", sa.BigInteger(), nullable=False),
        sa.Column("actual_nanos", sa.BigInteger(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'held') = (actual_nanos IS NULL AND settled_at IS NULL)",
            name=op.f("credit_reservations_settled_check"),
        ),
        sa.CheckConstraint(
            "purpose IN ('rewrite', 'answer', 'judge', 'case_generation', 'embedding')",
            name=op.f("credit_reservations_purpose_check"),
        ),
        sa.CheckConstraint(
            "status IN ('held', 'settled', 'expired')",
            name=op.f("credit_reservations_status_check"),
        ),
        sa.CheckConstraint("actual_nanos >= 0", name=op.f("credit_reservations_actual_check")),
        sa.CheckConstraint("held_nanos > 0", name=op.f("credit_reservations_held_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("credit_reservations_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("credit_reservations_pkey")),
    )
    op.create_index(
        "credit_reservations_open_idx",
        "credit_reservations",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'held'"),
    )
    op.create_index(
        "credit_reservations_recent_idx",
        "credit_reservations",
        ["tenant_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(title) BETWEEN 1 AND 300", name=op.f("documents_title_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name=op.f("documents_tenant_id_fkey"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("documents_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("documents_tenant_id_id_key")),
    )
    op.create_index(
        "documents_recent_idx",
        "documents",
        ["tenant_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "memberships",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('owner', 'admin')", name=op.f("memberships_role_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("memberships_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "user_id", name=op.f("memberships_pkey")),
    )
    op.create_index(op.f("memberships_user_id_idx"), "memberships", ["user_id"], unique=False)
    op.create_table(
        "allowed_origins",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "origin ~ '^https?://[a-z0-9.-]+(:[0-9]{1,5})?$'",
            name=op.f("allowed_origins_origin_check"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("allowed_origins_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id", "assistant_id", "origin", name=op.f("allowed_origins_pkey")
        ),
    )
    op.create_table(
        "assistant_versions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("retrieval_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'frozen') = (frozen_at IS NOT NULL)",
            name=op.f("assistant_versions_frozen_at_check"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'frozen')", name=op.f("assistant_versions_status_check")
        ),
        sa.CheckConstraint(
            "length(instructions) <= 20000", name=op.f("assistant_versions_instructions_check")
        ),
        sa.CheckConstraint("number > 0", name=op.f("assistant_versions_number_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("assistant_versions_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("assistant_versions_pkey")),
        sa.UniqueConstraint(
            "tenant_id",
            "assistant_id",
            "id",
            name=op.f("assistant_versions_tenant_id_assistant_id_id_key"),
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "assistant_id",
            "number",
            name=op.f("assistant_versions_tenant_id_assistant_id_number_key"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("assistant_versions_tenant_id_id_key")),
    )
    op.create_index(
        "one_draft_per_assistant",
        "assistant_versions",
        ["assistant_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=True),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("content_sha256", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("content_deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "media_type IN ('application/pdf', 'text/markdown', 'text/plain')",
            name=op.f("document_versions_media_type_check"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')",
            name=op.f("document_versions_status_check"),
        ),
        sa.CheckConstraint(
            "content_deleted_at IS NOT NULL OR storage_key IS NOT NULL",
            name=op.f("document_versions_storage_key_check"),
        ),
        sa.CheckConstraint("number > 0", name=op.f("document_versions_number_check")),
        sa.CheckConstraint(
            "page_count BETWEEN 1 AND 500", name=op.f("document_versions_page_count_check")
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20971520", name=op.f("document_versions_size_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name=op.f("document_versions_tenant_id_document_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("document_versions_pkey")),
        sa.UniqueConstraint(
            "tenant_id",
            "document_id",
            "number",
            name=op.f("document_versions_tenant_id_document_id_number_key"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("document_versions_tenant_id_id_key")),
    )
    op.create_table(
        "eval_cases",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("expected", sa.Text(), nullable=False),
        sa.Column("reference_answer", sa.Text(), nullable=True),
        sa.Column("critical", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "expected IN ('answer', 'cannot_answer')", name=op.f("eval_cases_expected_check")
        ),
        sa.CheckConstraint(
            "origin IN ('manual', 'generated')", name=op.f("eval_cases_origin_check")
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name=op.f("eval_cases_approval_check"),
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR expected = 'cannot_answer' OR reference_answer IS NOT NULL",
            name=op.f("eval_cases_reference_answer_check"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'archived')", name=op.f("eval_cases_status_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("eval_cases_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("eval_cases_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("eval_cases_tenant_id_id_key")),
    )
    op.create_index(
        op.f("eval_cases_tenant_id_assistant_id_status_idx"),
        "eval_cases",
        ["tenant_id", "assistant_id", "status"],
        unique=False,
    )
    op.create_table(
        "publishable_keys",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "key ~ '^pk_(live|test)_[A-Za-z0-9]{24,}$'", name=op.f("publishable_keys_key_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("publishable_keys_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("publishable_keys_pkey")),
        sa.UniqueConstraint("key", name=op.f("publishable_keys_key_key")),
    )
    op.create_index(
        op.f("publishable_keys_tenant_id_assistant_id_idx"),
        "publishable_keys",
        ["tenant_id", "assistant_id"],
        unique=False,
    )
    op.create_table(
        "widget_sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("widget_sessions_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("widget_sessions_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("widget_sessions_tenant_id_id_key")),
        sa.UniqueConstraint("token_hash", name=op.f("widget_sessions_token_hash_key")),
    )
    op.create_index(
        op.f("widget_sessions_tenant_id_expires_at_idx"),
        "widget_sessions",
        ["tenant_id", "expires_at"],
        unique=False,
    )
    op.create_table(
        "assistant_version_documents",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_version_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_version_id"],
            ["assistant_versions.tenant_id", "assistant_versions.id"],
            name=op.f("assistant_version_documents_tenant_id_assistant_version_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_version_id"],
            ["document_versions.tenant_id", "document_versions.id"],
            name=op.f("assistant_version_documents_tenant_id_document_version_id_fkey"),
        ),
        sa.PrimaryKeyConstraint(
            "assistant_version_id",
            "document_version_id",
            name=op.f("assistant_version_documents_pkey"),
        ),
    )
    op.create_index(
        op.f("assistant_version_documents_tenant_id_document_version_id_idx"),
        "assistant_version_documents",
        ["tenant_id", "document_version_id"],
        unique=False,
    )
    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english', content)", persisted=True),
            nullable=True,
        ),
        sa.CheckConstraint("ordinal >= 0", name=op.f("chunks_ordinal_check")),
        sa.CheckConstraint("token_count > 0", name=op.f("chunks_token_count_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_version_id"],
            ["document_versions.tenant_id", "document_versions.id"],
            name=op.f("chunks_tenant_id_document_version_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("chunks_pkey")),
        sa.UniqueConstraint(
            "document_version_id",
            "embedding_model",
            "ordinal",
            name=op.f("chunks_document_version_id_embedding_model_ordinal_key"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("chunks_tenant_id_id_key")),
    )
    op.create_index("chunks_search_idx", "chunks", ["search"], unique=False, postgresql_using="gin")
    op.create_index(
        op.f("chunks_tenant_id_document_version_id_embedding_model_idx"),
        "chunks",
        ["tenant_id", "document_version_id", "embedding_model"],
        unique=False,
    )
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("widget_session_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_message_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("source IN ('widget', 'test')", name=op.f("conversations_source_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("conversations_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "widget_session_id"],
            ["widget_sessions.tenant_id", "widget_sessions.id"],
            name=op.f("conversations_tenant_id_widget_session_id_fkey"),
            ondelete="SET NULL (widget_session_id)",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("conversations_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("conversations_tenant_id_id_key")),
    )
    op.create_index(
        "conversations_recent_idx",
        "conversations",
        ["tenant_id", sa.literal_column("last_message_at DESC")],
        unique=False,
    )
    op.create_index(
        op.f("conversations_tenant_id_widget_session_id_idx"),
        "conversations",
        ["tenant_id", "widget_session_id"],
        unique=False,
    )
    op.create_table(
        "eval_case_sources",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["eval_cases.tenant_id", "eval_cases.id"],
            name=op.f("eval_case_sources_tenant_id_case_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name=op.f("eval_case_sources_tenant_id_document_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("eval_case_sources_pkey")),
    )
    op.create_index(
        op.f("eval_case_sources_tenant_id_case_id_idx"),
        "eval_case_sources",
        ["tenant_id", "case_id"],
        unique=False,
    )
    op.create_table(
        "eval_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_version_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_run_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("test_set_hash", sa.LargeBinary(), nullable=False),
        sa.Column("judge_model", sa.Text(), nullable=False),
        sa.Column("thresholds", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("case_count", sa.Integer(), nullable=True),
        sa.Column("pass_count", sa.Integer(), nullable=True),
        sa.Column("critical_failures", sa.Integer(), nullable=True),
        sa.Column("gate_passed", sa.Boolean(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "gate_passed IS NULL OR status = 'completed'", name=op.f("eval_runs_gate_passed_check")
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name=op.f("eval_runs_status_check"),
        ),
        sa.CheckConstraint(
            "case_count >= 0 AND pass_count >= 0", name=op.f("eval_runs_counts_check")
        ),
        sa.CheckConstraint(
            "critical_failures >= 0", name=op.f("eval_runs_critical_failures_check")
        ),
        sa.CheckConstraint("pass_count <= case_count", name=op.f("eval_runs_pass_count_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id", "assistant_version_id"],
            [
                "assistant_versions.tenant_id",
                "assistant_versions.assistant_id",
                "assistant_versions.id",
            ],
            name=op.f("eval_runs_tenant_id_assistant_id_assistant_version_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "baseline_run_id"],
            ["eval_runs.tenant_id", "eval_runs.id"],
            name=op.f("eval_runs_tenant_id_baseline_run_id_fkey"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("eval_runs_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("eval_runs_tenant_id_id_key")),
    )
    op.create_index(
        "eval_runs_version_idx",
        "eval_runs",
        ["tenant_id", "assistant_version_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "eval_results",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("case_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("answer_correct", sa.Boolean(), nullable=True),
        sa.Column("faithful", sa.Boolean(), nullable=True),
        sa.Column("refusal_correct", sa.Boolean(), nullable=True),
        sa.Column("recall_at_k", sa.REAL(), nullable=True),
        sa.Column("judge_reason", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("cost_nanos", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('answer', 'cannot_answer', 'error')",
            name=op.f("eval_results_outcome_check"),
        ),
        sa.CheckConstraint("cost_nanos >= 0", name=op.f("eval_results_cost_check")),
        sa.CheckConstraint("recall_at_k BETWEEN 0 AND 1", name=op.f("eval_results_recall_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["eval_cases.tenant_id", "eval_cases.id"],
            name=op.f("eval_results_tenant_id_case_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["eval_runs.tenant_id", "eval_runs.id"],
            name=op.f("eval_results_tenant_id_run_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "case_id", name=op.f("eval_results_pkey")),
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_version_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'complete'"), nullable=False),
        sa.Column("cannot_answer_reason", sa.Text(), nullable=True),
        sa.Column("cost_nanos", sa.BigInteger(), nullable=True),
        sa.Column("first_token_ms", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('user', 'assistant')", name=op.f("messages_role_check")),
        sa.CheckConstraint(
            "status IN ('complete', 'cannot_answer', 'error')", name=op.f("messages_status_check")
        ),
        sa.CheckConstraint("cost_nanos >= 0", name=op.f("messages_cost_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_version_id"],
            ["assistant_versions.tenant_id", "assistant_versions.id"],
            name=op.f("messages_tenant_id_assistant_version_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["conversations.tenant_id", "conversations.id"],
            name=op.f("messages_tenant_id_conversation_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("messages_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("messages_tenant_id_id_key")),
    )
    op.create_index(
        op.f("messages_tenant_id_conversation_id_created_at_idx"),
        "messages",
        ["tenant_id", "conversation_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('open', 'closed')", name=op.f("tickets_status_check")),
        sa.CheckConstraint("length(email) BETWEEN 3 AND 320", name=op.f("tickets_email_check")),
        sa.CheckConstraint(
            "length(question) BETWEEN 1 AND 5000", name=op.f("tickets_question_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("tickets_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["conversations.tenant_id", "conversations.id"],
            name=op.f("tickets_tenant_id_conversation_id_fkey"),
            ondelete="SET NULL (conversation_id)",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("tickets_pkey")),
    )
    op.create_index(
        "tickets_open_idx",
        "tickets",
        ["tenant_id", "status", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        op.f("tickets_tenant_id_conversation_id_idx"),
        "tickets",
        ["tenant_id", "conversation_id"],
        unique=False,
    )
    op.create_table(
        "message_citations",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("number > 0", name=op.f("message_citations_number_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "chunk_id"],
            ["chunks.tenant_id", "chunks.id"],
            name=op.f("message_citations_tenant_id_chunk_id_fkey"),
            ondelete="SET NULL (chunk_id)",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name=op.f("message_citations_tenant_id_document_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "message_id"],
            ["messages.tenant_id", "messages.id"],
            name=op.f("message_citations_tenant_id_message_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("message_id", "number", name=op.f("message_citations_pkey")),
    )
    op.create_index(
        op.f("message_citations_tenant_id_chunk_id_idx"),
        "message_citations",
        ["tenant_id", "chunk_id"],
        unique=False,
    )
    op.create_foreign_key(
        "assistants_published_version_fkey",
        "assistants",
        "assistant_versions",
        ["tenant_id", "id", "published_version_id"],
        ["tenant_id", "assistant_id", "id"],
        use_alter=True,
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.drop_constraint("assistants_published_version_fkey", "assistants", type_="foreignkey")
    op.drop_table("message_citations")
    op.drop_table("tickets")
    op.drop_table("messages")
    op.drop_table("eval_results")
    op.drop_table("eval_runs")
    op.drop_table("eval_case_sources")
    op.drop_table("conversations")
    op.drop_table("chunks")
    op.drop_table("assistant_version_documents")
    op.drop_table("widget_sessions")
    op.drop_table("publishable_keys")
    op.drop_table("eval_cases")
    op.drop_table("document_versions")
    op.drop_table("assistant_versions")
    op.drop_table("allowed_origins")
    op.drop_table("memberships")
    op.drop_table("documents")
    op.drop_table("credit_reservations")
    op.drop_table("credit_purchases")
    op.drop_table("credit_accounts")
    op.drop_table("assistants")
    op.drop_table("tenants")
    op.drop_table("rate_limits")
