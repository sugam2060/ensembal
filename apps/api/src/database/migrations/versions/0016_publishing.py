"""Publishing needs a passing retrieval run as well as a passing agent run.

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | None = None
depends_on: str | None = None


def passed(suite: str) -> str:
    return (
        "EXISTS (SELECT 1 FROM eval_runs WHERE assistant_version_id = NEW.published_version_id "
        f"AND suite = '{suite}' AND gate_passed)"
    )


def gate(condition: str) -> None:
    # Replaced in place, so the trigger stays.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION require_passed_eval() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.published_version_id IS NOT NULL AND NOT ({condition}) THEN
                RAISE EXCEPTION 'version % has no passing eval run', NEW.published_version_id;
            END IF;
            RETURN NEW;
        END $$
        """
    )


def upgrade() -> None:
    op.drop_constraint(op.f("eval_runs_agent_gate_check"), "eval_runs")
    gate(f"{passed('rag')} AND {passed('agent')}")


def downgrade() -> None:
    gate(passed("agent"))
    op.execute("UPDATE eval_runs SET gate_passed = NULL WHERE suite = 'rag'")
    op.create_check_constraint(
        op.f("eval_runs_agent_gate_check"), "eval_runs", "gate_passed IS NULL OR suite = 'agent'"
    )
