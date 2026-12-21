"""ChatSessionStore: lưu và khôi phục state + lịch sử chat từ bảng `chat_sessions`.

Nếu DB chưa migrate hoặc engine không khả dụng (test offline), mọi thao tác đều bỏ qua
an toàn và để bộ nhớ RAM xử lý bình thường.
"""

import logging
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.models.chat_session import ChatSession

logger = logging.getLogger(__name__)

MAX_STORED_MESSAGES = 60  # giữ tối đa 30 lượt hỏi-đáp gần nhất cho UI


class ChatSessionStore:
    """Đọc/ghi state và danh sách tin nhắn UI theo `(conversation_id, mode)`."""

    def __init__(self, engine: AsyncEngine | None):
        self.engine = engine

    async def load_state(self, mode: str, conversation_id: str) -> dict[str, Any] | None:
        """Lấy `state_json` đã lưu (None nếu chưa có hoặc DB không sẵn sàng)."""
        if self.engine is None:
            return None
        try:
            async with AsyncSession(self.engine) as session:
                stmt = select(ChatSession.state_json).where(
                    ChatSession.conversation_id == conversation_id,
                    ChatSession.mode == mode,
                )
                return (await session.execute(stmt)).scalar_one_or_none()
        except (SQLAlchemyError, OSError):
            logger.debug("Không đọc được chat_sessions.state_json", exc_info=True)
            return None

    async def load_messages(self, mode: str, conversation_id: str) -> list[dict[str, Any]]:
        """Lấy lịch sử tin nhắn đã định dạng cho UI (`messages_json`)."""
        if self.engine is None:
            return []
        try:
            async with AsyncSession(self.engine) as session:
                stmt = select(ChatSession.messages_json).where(
                    ChatSession.conversation_id == conversation_id,
                    ChatSession.mode == mode,
                )
                rows = (await session.execute(stmt)).scalar_one_or_none()
                return list(rows) if isinstance(rows, list) else []
        except (SQLAlchemyError, OSError):
            logger.debug("Không đọc được chat_sessions.messages_json", exc_info=True)
            return []

    async def save_turn(
        self,
        mode: str,
        conversation_id: str,
        state_json: dict[str, Any],
        user_text: str,
        assistant_entry: dict[str, Any],
    ) -> None:
        """Upsert `state_json` và nối cặp (user, assistant) vào `messages_json`."""
        if self.engine is None:
            return
        try:
            async with AsyncSession(self.engine) as session:
                stmt = select(ChatSession).where(
                    ChatSession.conversation_id == conversation_id,
                    ChatSession.mode == mode,
                )
                row = (await session.execute(stmt)).scalar_one_or_none()
                pair = [{"role": "user", "text": user_text}, assistant_entry]
                if row is None:
                    row = ChatSession(
                        conversation_id=conversation_id,
                        mode=mode,
                        state_json=state_json,
                        messages_json=pair,
                    )
                    session.add(row)
                else:
                    existing = (
                        list(row.messages_json) if isinstance(row.messages_json, list) else []
                    )
                    row.state_json = state_json
                    row.messages_json = (existing + pair)[-MAX_STORED_MESSAGES:]
                    row.updated_at = (await session.execute(text("SELECT now()"))).scalar_one()
                await session.commit()
        except (SQLAlchemyError, OSError):
            logger.warning("Không lưu được chat_sessions", exc_info=True)

    async def clear(self, conversation_id: str, mode: str | None = None) -> None:
        """Xóa phiên hội thoại khỏi `chat_sessions` (khi người dùng reset)."""
        if self.engine is None:
            return
        try:
            async with AsyncSession(self.engine) as session:
                stmt = delete(ChatSession).where(ChatSession.conversation_id == conversation_id)
                if mode is not None:
                    stmt = stmt.where(ChatSession.mode == mode)
                await session.execute(stmt)
                await session.commit()
        except (SQLAlchemyError, OSError):
            logger.debug("Không xóa được chat_sessions", exc_info=True)
