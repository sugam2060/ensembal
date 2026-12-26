"""Parsing: a credit purpose for it, and the app can queue a parse job and no other.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | None = None
depends_on: str | None = None

SIGNATURE = "queue_ingestion(uuid, uuid)"
CONSTRAINT = "credit_reservations_purpose_check"
PURPOSES = "'rewrite', 'answer', 'judge', 'case_generation', 'embedding', 'caption', 'rerank'"


def allow(purposes: str) -> None:
    op.drop_constraint(op.f(CONSTRAINT), "credit_reservations")
    op.create_check_constraint(op.f(CONSTRAINT), "credit_reservations", f"purpose IN ({purposes})")


def upgrade() -> None:
    op.add_column("document_versions", sa.Column("parse_job_id", sa.Text(), nullable=True))
    op.add_column("document_versions", sa.Column("parse_reservation_id", sa.Uuid(), nullable=True))
    op.create_index(
        "documents_live_title_idx",
        "documents",
        ["tenant_id", "assistant_id", "title"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    allow(f"{PURPOSES}, 'parse'")
    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    # One parse at a time (the lock): parsing uses a lot of memory.
    op.execute(
        """
        CREATE FUNCTION queue_ingestion(p_tenant uuid, p_version uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM current_tenant_id() THEN
                RAISE EXCEPTION 'not the current account';
            END IF;
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'ingestion', 'ingestion:parse', 0, 'ingestion', NULL,
                jsonb_build_object('tenant_id', p_tenant, 'version_id', p_version), NULL, 'ordered'
            )::procrastinate_job_to_defer_v2]);
        END
        $$
        """
    )
    op.execute(f"ALTER FUNCTION {SIGNATURE} OWNER TO app_definer")
    op.execute(f"REVOKE EXECUTE ON FUNCTION {SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO app_rw")
    op.execute("REVOKE CREATE ON SCHEMA public FROM app_definer")


def downgrade() -> None:
    op.drop_index("documents_live_title_idx", "documents")
    op.drop_column("document_versions", "parse_reservation_id")
    op.drop_column("document_versions", "parse_job_id")
    op.execute(f"DROP FUNCTION {SIGNATURE}")
    op.execute("DELETE FROM credit_reservations WHERE purpose = 'parse'")
    allow(PURPOSES)
