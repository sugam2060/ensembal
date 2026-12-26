"""What kind of thing a chunk is, its hash, and its figure.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("chunks", sa.Column("kind", sa.Text(), nullable=False))
    op.add_column("chunks", sa.Column("content_hash", sa.LargeBinary(), nullable=False))
    op.add_column("chunks", sa.Column("image_key", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("chunks_kind_check"), "chunks", "kind IN ('text', 'table', 'figure')"
    )
    op.create_index(
        op.f("chunks_tenant_id_content_hash_idx"), "chunks", ["tenant_id", "content_hash"]
    )


def downgrade() -> None:
    op.drop_index(op.f("chunks_tenant_id_content_hash_idx"), "chunks")
    op.drop_constraint(op.f("chunks_kind_check"), "chunks")
    for column in ("image_key", "content_hash", "kind"):
        op.drop_column("chunks", column)
