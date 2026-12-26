"""Evals in two suites, what a run used, per-result scores, and a stricter publish gate.

Revision ID: 0015
Revises: 0014
"""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | None = None
depends_on: str | None = None

SIGNATURE = "queue_eval_run(uuid, uuid)"
SUITE = "suite IN ('rag', 'agent')"


def gate(condition: str) -> None:
    # Replaced in place, so the trigger and ownership stay.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION require_passed_eval() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.published_version_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM eval_runs
                 WHERE assistant_version_id = NEW.published_version_id AND gate_passed{condition}
            ) THEN
                RAISE EXCEPTION 'version % has no passing eval run', NEW.published_version_id;
            END IF;
            RETURN NEW;
        END $$
        """
    )


def jsonb(name: str, empty: str) -> "sa.Column[Any]":
    return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text(empty))


def suite() -> "sa.Column[str]":
    return sa.Column("suite", sa.Text(), nullable=False, server_default="agent")


def upgrade() -> None:
    op.add_column("eval_cases", suite())
    op.add_column("eval_cases", sa.Column("category", sa.Text(), nullable=True))
    op.create_check_constraint(op.f("eval_cases_suite_check"), "eval_cases", SUITE)
    # Retrieval cannot refuse, so every retrieval question has an answer to find.
    op.create_check_constraint(
        op.f("eval_cases_rag_expected_check"),
        "eval_cases",
        "suite = 'agent' OR expected = 'answer'",
    )

    op.add_column("eval_runs", suite())
    op.add_column("eval_runs", jsonb("config", "'{}'"))
    op.add_column("eval_runs", sa.Column("error", sa.Text(), nullable=True))
    op.create_check_constraint(op.f("eval_runs_suite_check"), "eval_runs", SUITE)
    # Only the agent is published, so only its runs have a gate.
    op.create_check_constraint(
        op.f("eval_runs_agent_gate_check"), "eval_runs", "gate_passed IS NULL OR suite = 'agent'"
    )

    op.add_column("eval_results", jsonb("scores", "'{}'"))
    op.add_column("eval_results", jsonb("retrieved", "'[]'"))
    op.add_column("eval_results", sa.Column("human_agrees", sa.Boolean(), nullable=True))
    # A case that failed to run is tried again on resume, and a person marks results.
    op.execute("GRANT UPDATE ON eval_results TO app_rw")

    gate(" AND suite = 'agent'")

    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    op.execute(
        """
        CREATE FUNCTION queue_eval_run(p_tenant uuid, p_run uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM current_tenant_id() THEN
                RAISE EXCEPTION 'not the current account';
            END IF;
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'evals', 'evals:run', 0, p_run::text, NULL,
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
    gate("")
    op.execute("REVOKE UPDATE ON eval_results FROM app_rw")
    for column in ("human_agrees", "retrieved", "scores"):
        op.drop_column("eval_results", column)
    op.drop_constraint(op.f("eval_runs_agent_gate_check"), "eval_runs")
    op.drop_constraint(op.f("eval_runs_suite_check"), "eval_runs")
    for column in ("error", "config", "suite"):
        op.drop_column("eval_runs", column)
    op.drop_constraint(op.f("eval_cases_rag_expected_check"), "eval_cases")
    op.drop_constraint(op.f("eval_cases_suite_check"), "eval_cases")
    for column in ("category", "suite"):
        op.drop_column("eval_cases", column)
