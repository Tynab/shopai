"""Cấu hình đọc từ biến môi trường (và file .env nếu có)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} phải là số nguyên, đang là {raw!r}") from exc


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} phải là số, đang là {raw!r}") from exc


def _list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = ""
    openai_model: str = "gpt-5-mini"
    openai_timeout: float = 15.0
    openai_reasoning_effort: str = ""
    openai_max_output_tokens: int = 2000
    openai_max_concurrent: int = 8
    openai_max_calls_per_minute: int = 60

    frontend_origins: list[str] = field(default_factory=list)

    db_host: str = ""
    db_port: int = 5432
    db_user: str = ""
    db_password: str = ""
    db_database: str = ""
    db_sslmode: str = "require"
    db_sslrootcert: str = ""
    db_pool_max_size: int = 5

    order_max_quantity_per_product: int = 10
    order_max_total_quantity: int = 30
    order_hold_hours: float = 24.0
    order_rate_limit_per_hour: int = 10
    order_lookup_rate_limit_per_minute: int = 10

    chat_history_limit: int = 20
    chat_max_conversations: int = 1000
    chat_rate_limit_per_minute: int = 20

    @property
    def postgres_enabled(self) -> bool:
        # Mật khẩu có thể để trống khi PostgreSQL dùng trust/peer hoặc .pgpass.
        return bool(self.db_host and self.db_user and self.db_database)

    @property
    def openai_enabled(self) -> bool:
        return bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-5-mini",
        openai_timeout=_float("OPENAI_TIMEOUT_SECONDS", 15.0),
        openai_reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT", "").strip(),
        openai_max_output_tokens=_int("OPENAI_MAX_OUTPUT_TOKENS", 2000),
        openai_max_concurrent=_int("OPENAI_MAX_CONCURRENT", 8),
        openai_max_calls_per_minute=_int("OPENAI_MAX_CALLS_PER_MINUTE", 60),
        frontend_origins=_list("FRONTEND_ORIGIN", "http://localhost:3000,http://127.0.0.1:3000"),
        db_host=os.getenv("DB_HOST", "").strip(),
        db_port=_int("DB_PORT", 5432),
        db_user=os.getenv("DB_USER", "").strip(),
        db_password=os.getenv("DB_PASSWORD", ""),
        db_database=os.getenv("DB_DATABASE", "").strip(),
        db_sslmode=os.getenv("DB_SSLMODE", "require").strip(),
        db_sslrootcert=os.getenv("DB_SSLROOTCERT", "").strip(),
        db_pool_max_size=_int("DB_POOL_MAX_SIZE", 5),
        order_max_quantity_per_product=_int("ORDER_MAX_QUANTITY_PER_PRODUCT", 10),
        order_max_total_quantity=_int("ORDER_MAX_TOTAL_QUANTITY", 30),
        order_hold_hours=_float("ORDER_HOLD_HOURS", 24.0),
        order_rate_limit_per_hour=_int("ORDER_RATE_LIMIT_PER_HOUR", 10),
        order_lookup_rate_limit_per_minute=_int("ORDER_LOOKUP_RATE_LIMIT_PER_MINUTE", 10),
        chat_history_limit=_int("CHAT_HISTORY_LIMIT", 20),
        chat_max_conversations=_int("CHAT_MAX_CONVERSATIONS", 1000),
        chat_rate_limit_per_minute=_int("CHAT_RATE_LIMIT_PER_MINUTE", 20),
    )
