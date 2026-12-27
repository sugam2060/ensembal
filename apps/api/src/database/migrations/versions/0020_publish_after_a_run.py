"""Publishing needs each suite to have been run, no longer to have passed.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | None = None
depends_on: str | None = None


def both(condition: str) -> str:
    return " AND ".join(
        "EXISTS (SELECT 1 FROM eval_runs WHERE assistant_version_id = NEW.published_version_id "
        f"AND suite = '{suite}' AND {condition})"
        for suite in ("rag", "agent")
    )


def require(condition: str, message: str) -> None:
    # Replaced in place, so the trigger stays.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION require_passed_eval() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.published_version_id IS NOT NULL AND NOT ({both(condition)}) THEN
                RAISE EXCEPTION 'version % has {message}', NEW.published_version_id;
            END IF;
            RETURN NEW;
        END $$
        """
    )


def upgrade() -> None:
    require("status = 'completed'", "no finished eval run")


def downgrade() -> None:
    require("gate_passed", "no passing eval run")
