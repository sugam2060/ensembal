"""A parse job waiting to be retried no longer holds up every other parse.

Still one at a time. In 'ordered' mode a job scheduled for later kept the lock, so one
failing removal of files would have stopped all parsing until its turn came.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None


def define(mode: str) -> None:
    # Replaced in place, so its owner and grants stay as 0012 set them.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION queue_ingestion(p_tenant uuid, p_version uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM current_tenant_id() THEN
                RAISE EXCEPTION 'not the current account';
            END IF;
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'ingestion', 'ingestion:parse', 0, 'ingestion', NULL,
                jsonb_build_object('tenant_id', p_tenant, 'version_id', p_version), NULL, '{mode}'
            )::procrastinate_job_to_defer_v2]);
        END
        $$
        """
    )


def upgrade() -> None:
    define("mutex")


def downgrade() -> None:
    define("ordered")
