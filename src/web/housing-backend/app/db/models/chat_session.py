"""Lịch sử và trạng thái hội thoại chatbot: bảng `chat_sessions`.

Lưu tách biệt theo `(conversation_id, mode)` để khôi phục cả state lẫn thẻ giao diện
sau khi khởi động lại server hoặc tải lại trang (F5).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Pk


class ChatSession(Base):
    """Một phiên hội thoại của mode recommendation hoặc prediction."""

    __tablename__ = "chat_sessions"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('recommendation', 'prediction')", name="chat_sessions_mode_check",
        ),
        UniqueConstraint("conversation_id", "mode", name="chat_sessions_conversation_mode_key"),
        Index("chat_sessions_updated_at_idx", "updated_at"),
    )

    id: Mapped[Pk]
    conversation_id: Mapped[str]
    mode: Mapped[str]
    state_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"),
    )
    messages_json: Mapped[list[Any]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(),
    )
