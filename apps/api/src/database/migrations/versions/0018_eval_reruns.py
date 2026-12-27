"""One case of a run, run again: the latest attempt for each, and the job that does it.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | None = None
depends_on: str | None = None

SIGNATURE = "queue_eval_rerun(uuid, uuid, uuid)"
TENANT_TABLES = ("eval_reruns",)


def upgrade() -> None:
    op.create_table(
        "eval_reruns",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("counts", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("config", postgresql.JSONB(), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("cost_nanos", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", "case_id", name=op.f("eval_reruns_pkey")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["eval_runs.tenant_id", "eval_runs.id"],
            name=op.f("eval_reruns_tenant_id_run_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["eval_cases.tenant_id", "eval_cases.id"],
            name=op.f("eval_reruns_tenant_id_case_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')",
            name=op.f("eval_reruns_status_check"),
        ),
        sa.CheckConstraint("cost_nanos >= 0", name=op.f("eval_reruns_cost_check")),
    )
    op.create_index(
        op.f("eval_reruns_tenant_id_run_id_idx"), "eval_reruns", ["tenant_id", "run_id"]
    )

    op.execute("ALTER TABLE eval_reruns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE eval_reruns FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON eval_reruns "
        "USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid) "
        "WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON eval_reruns TO app_rw")

    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    # The run's lock: a re-run and the run itself are never worked on together.
    op.execute(
        """
        CREATE FUNCTION queue_eval_rerun(p_tenant uuid, p_run uuid, p_case uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM current_tenant_id() THEN
                RAISE EXCEPTION 'not the current account';
            END IF;
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'evals', 'evals:rerun', 0, p_run::text, NULL,
                jsonb_build_object('tenant_id', p_tenant, 'run_id', p_run, 'case_id', p_case),
                NULL, 'mutex'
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
    op.execute(f"DROP FUNCTION {SIGNATURE}")
    op.drop_table("eval_reruns")
