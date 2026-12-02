"""Protect existing and manually placed task blocks from automatic replanning."""

from alembic import op
import sqlalchemy as sa

revision = "d790bf102c31"
down_revision = "e43b6c17dc25"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "task_time_blocks",
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("task_time_blocks", "is_locked")
