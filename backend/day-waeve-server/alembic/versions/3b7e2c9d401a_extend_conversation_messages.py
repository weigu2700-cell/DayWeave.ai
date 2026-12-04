"""extend conversation and message entities

Revision ID: 3b7e2c9d401a
Revises: 9c4f2a1b8d30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3b7e2c9d401a"
down_revision: str | Sequence[str] | None = "9c4f2a1b8d30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("conversations", "title", type_=sa.String(200), existing_type=sa.String(100))
    op.add_column("messages", sa.Column("sequence", sa.Integer(), nullable=True))
    # 旧消息按稳定顺序编号，避免迁移时丢失历史数据。
    op.execute("""
        WITH numbered AS (
            SELECT id, row_number() OVER (
                PARTITION BY conversation_id ORDER BY created_at, id
            ) AS sequence
            FROM messages
        )
        UPDATE messages SET sequence = numbered.sequence
        FROM numbered WHERE messages.id = numbered.id
    """)
    op.alter_column("messages", "sequence", nullable=False)
    op.add_column("messages", sa.Column("run_id", sa.Uuid(), nullable=True))
    op.add_column("messages", sa.Column("run_status", sa.String(), nullable=True))
    op.add_column("messages", sa.Column("stop_reason", sa.String(), nullable=True))
    op.add_column("messages", sa.Column("business_state", sa.String(), nullable=True))
    op.add_column("messages", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE messages SET updated_at = created_at")
    op.alter_column("messages", "updated_at", nullable=False, server_default=sa.text("now()"))
    op.alter_column("messages", "content", existing_type=sa.Text(), nullable=True)
    op.create_unique_constraint("uq_message_conversation_sequence", "messages", ["conversation_id", "sequence"])
    op.create_index(
        "uq_message_conversation_pending_assistant", "messages", ["conversation_id"],
        unique=True, postgresql_where=sa.text("role = 'assistant' AND run_status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_message_conversation_pending_assistant", table_name="messages")
    op.drop_constraint("uq_message_conversation_sequence", "messages", type_="unique")
    op.execute("UPDATE messages SET content = '' WHERE content IS NULL")
    op.alter_column("messages", "content", existing_type=sa.Text(), nullable=False)
    for column in ("updated_at", "business_state", "stop_reason", "run_status", "run_id", "sequence"):
        op.drop_column("messages", column)
    op.alter_column("conversations", "title", type_=sa.String(100), existing_type=sa.String(200))
