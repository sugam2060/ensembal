"""Saved drafts state the answer length in words, not tokens.

The old default, 2048 tokens, becomes the new default, 300 words.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | None = None
depends_on: str | None = None


def convert(old: str, new: str, value: str) -> None:
    # Runs as the superuser, so row-level security does not hide any account's drafts.
    op.execute(
        f"UPDATE assistant_versions SET retrieval_settings = (retrieval_settings - '{old}') "
        f"|| jsonb_build_object('{new}', {value}) "
        f"WHERE jsonb_exists(retrieval_settings, '{old}')"
    )


def upgrade() -> None:
    words = "(retrieval_settings->>'max_answer_tokens')::int * 300 / 2048"
    convert("max_answer_tokens", "max_answer_words", f"least(1500, greatest(50, {words}))")


def downgrade() -> None:
    tokens = "(retrieval_settings->>'max_answer_words')::int * 2048 / 300"
    convert("max_answer_words", "max_answer_tokens", f"least(8192, greatest(1024, {tokens}))")
