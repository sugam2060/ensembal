"""Why a run's cases failed and the change suggested, one row per run.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | None = None
depends_on: str | None = None

SIGNATURE = "queue_eval_advice(uuid, uuid)"
TENANT_TABLES = ("eval_advice",)
CONSTRAINT = "credit_reservations_purpose_check"
PURPOSES = (
    "'rewrite', 'answer', 'judge', 'case_generation', 'embedding', 'caption', 'rerank', "
    "'parse', 'summary'"
)


def allow(purposes: str) -> None:
    op.drop_constraint(op.f(CONSTRAINT), "credit_reservations")
    op.create_check_constraint(op.f(CONSTRAINT), "credit_reservations", f"purpose IN ({purposes})")


def upgrade() -> None:
    allow(f"{PURPOSES}, 'advice'")
    op.create_table(
        "eval_advice",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("content", postgresql.JSONB(), nullable=True),
        sa.Column("base", postgresql.JSONB(), nullable=True),
        sa.Column("cost_nanos", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", name=op.f("eval_advice_pkey")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["eval_runs.tenant_id", "eval_runs.id"],
            name=op.f("eval_advice_tenant_id_run_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')",
            name=op.f("eval_advice_status_check"),
        ),
        sa.CheckConstraint("cost_nanos >= 0", name=op.f("eval_advice_cost_check")),
    )
    op.create_index(
        op.f("eval_advice_tenant_id_run_id_idx"), "eval_advice", ["tenant_id", "run_id"]
    )

    op.execute("ALTER TABLE eval_advice ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE eval_advice FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON eval_advice "
        "USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid) "
        "WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON eval_advice TO app_rw")

    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    op.execute(
        """
        CREATE FUNCTION queue_eval_advice(p_tenant uuid, p_run uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM current_tenant_id() THEN
                RAISE EXCEPTION 'not the current account';
            END IF;
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'evals', 'evals:advise', 0, p_run::text, NULL,
                jsonb_build_object('tenant_id', p_tenant, 'run_id', p_run), NULL, 'mutex'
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
    op.drop_table("eval_advice")
    op.execute("DELETE FROM credit_reservations WHERE purpose = 'advice'")
    allow(PURPOSES)
