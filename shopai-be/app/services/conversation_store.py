"""Lưu lịch sử hội thoại: bảng conversations/messages khi có PostgreSQL, ngược lại trong bộ nhớ.

Hội thoại chỉ được tạo khi có tin nhắn đầu tiên được lưu, để request rác không sinh dòng rỗng.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict

from app.config import get_settings
from app.schemas.chat import ChatMessage, ChatMode
from app.services import data_service


def _valid_uuid(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


class MemoryConversationStore:
    """LRU có giới hạn số hội thoại và số tin nhắn mỗi hội thoại để không rò rỉ bộ nhớ."""

    def __init__(self) -> None:
        self._conversations: OrderedDict[str, list[ChatMessage]] = OrderedDict()
        self._lock = threading.Lock()

    def resolve_id(self, conversation_id: str | None) -> str:
        conversation_id = _valid_uuid(conversation_id)
        with self._lock:
            if conversation_id and conversation_id in self._conversations:
                return conversation_id
        return str(uuid.uuid4())

    def load(self, conversation_id: str | None, mode: ChatMode) -> tuple[str, list[ChatMessage]]:
        limit = get_settings().chat_history_limit
        conversation_id = _valid_uuid(conversation_id)
        with self._lock:
            if conversation_id and conversation_id in self._conversations:
                self._conversations.move_to_end(conversation_id)
                return conversation_id, list(self._conversations[conversation_id][-limit:])
        return str(uuid.uuid4()), []

    def append(self, conversation_id: str, mode: ChatMode, messages: list[ChatMessage]) -> None:
        settings = get_settings()
        with self._lock:
            history = self._conversations.setdefault(conversation_id, [])
            self._conversations.move_to_end(conversation_id)
            history.extend(messages)
            del history[: max(0, len(history) - settings.chat_history_limit)]
            while len(self._conversations) > max(1, settings.chat_max_conversations):
                self._conversations.popitem(last=False)

    def reset(self) -> None:
        with self._lock:
            self._conversations.clear()


class PostgresConversationStore:
    def _exists(self, conn, conversation_id: str | None) -> bool:
        if not conversation_id:
            return False
        return (
            conn.execute("select 1 from public.conversations where id = %s", (conversation_id,)).fetchone() is not None
        )

    def resolve_id(self, conversation_id: str | None) -> str:
        conversation_id = _valid_uuid(conversation_id)
        with data_service.connect() as conn:
            if self._exists(conn, conversation_id):
                return conversation_id
        return str(uuid.uuid4())

    def load(self, conversation_id: str | None, mode: ChatMode) -> tuple[str, list[ChatMessage]]:
        limit = get_settings().chat_history_limit
        conversation_id = _valid_uuid(conversation_id)
        with data_service.connect() as conn:
            if not self._exists(conn, conversation_id):
                return str(uuid.uuid4()), []
            rows = conn.execute(
                """
                select role, content from (
                  select role, content, created_at, id
                  from public.messages
                  where conversation_id = %s and role in ('user', 'assistant')
                  order by created_at desc, id desc
                  limit %s
                ) recent
                order by created_at asc, id asc
                """,
                (conversation_id, limit),
            ).fetchall()
            return conversation_id, [ChatMessage(**row) for row in rows]

    def append(self, conversation_id: str, mode: ChatMode, messages: list[ChatMessage]) -> None:
        with data_service.connect() as conn, conn.transaction():
            conn.execute(
                "insert into public.conversations (id, mode) values (%s, %s) on conflict (id) do nothing",
                (conversation_id, mode.value),
            )
            with conn.cursor() as cur:
                # clock_timestamp() để tin nhắn trong cùng transaction vẫn có thứ tự thời gian.
                cur.executemany(
                    """
                    insert into public.messages (conversation_id, role, content, created_at)
                    values (%s, %s, %s, clock_timestamp())
                    """,
                    [(conversation_id, message.role, message.content) for message in messages],
                )


_memory_store = MemoryConversationStore()
_postgres_store = PostgresConversationStore()


def get_store() -> MemoryConversationStore | PostgresConversationStore:
    return _postgres_store if data_service.postgres_enabled() else _memory_store


def reset_memory_store() -> None:
    _memory_store.reset()
