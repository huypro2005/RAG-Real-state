"""chat_sessions: lưu state và lịch sử hội thoại của hai chatbot.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("conversation_id", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column(
            "state_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "messages_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mode IN ('recommendation', 'prediction')",
            name="chat_sessions_mode_check",
        ),
        sa.PrimaryKeyConstraint("id", name="chat_sessions_pkey"),
        sa.UniqueConstraint(
            "conversation_id", "mode", name="chat_sessions_conversation_mode_key",
        ),
    )
    op.create_index("chat_sessions_updated_at_idx", "chat_sessions", ["updated_at"])


def downgrade() -> None:
    op.drop_index("chat_sessions_updated_at_idx", table_name="chat_sessions")
    op.drop_table("chat_sessions")
