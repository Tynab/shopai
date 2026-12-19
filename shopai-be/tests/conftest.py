"""Fixture dùng chung.

Mặc định test chạy với dữ liệu mẫu. Đặt TEST_DATABASE_HOST (và TEST_DATABASE_PORT/USER/PASSWORD/NAME
nếu cần) để chạy thêm cùng bộ test trên PostgreSQL thật: schema.sql + seed.sql được nạp lại trước mỗi test.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.routers import chat as chat_router
from app.routers import orders as orders_router
from app.services import chat_service, conversation_store, data_service, mock_data

SUPABASE_DIR = Path(__file__).resolve().parents[1] / "supabase"
ENV_KEYS = (
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "OPENAI_REASONING_EFFORT",
    "DB_HOST",
    "DB_PORT",
    "DB_USER",
    "DB_PASSWORD",
    "DB_DATABASE",
    "DB_SSLMODE",
    "CHAT_HISTORY_LIMIT",
    "CHAT_MAX_CONVERSATIONS",
    "CHAT_RATE_LIMIT_PER_MINUTE",
    "OPENAI_MAX_CONCURRENT",
    "OPENAI_MAX_CALLS_PER_MINUTE",
    "ORDER_MAX_QUANTITY_PER_PRODUCT",
    "ORDER_MAX_TOTAL_QUANTITY",
    "ORDER_HOLD_HOURS",
    "ORDER_RATE_LIMIT_PER_HOUR",
    "ORDER_LOOKUP_RATE_LIMIT_PER_MINUTE",
)


def _pg_params() -> dict | None:
    host = os.getenv("TEST_DATABASE_HOST")
    if not host:
        return None
    return {
        "host": host,
        "port": os.getenv("TEST_DATABASE_PORT", "5432"),
        "user": os.getenv("TEST_DATABASE_USER", "postgres"),
        "password": os.getenv("TEST_DATABASE_PASSWORD", ""),
        "dbname": os.getenv("TEST_DATABASE_NAME", "shopai_test"),
    }


def _reset_postgres(params: dict) -> None:
    conninfo = psycopg.conninfo.make_conninfo(**{k: v for k, v in params.items() if v}, sslmode="disable")
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute(
            "drop table if exists public.messages, public.conversations, public.order_items,"
            " public.orders, public.faqs, public.products cascade"
        )
        conn.execute("drop sequence if exists public.order_number_seq")
        conn.execute((SUPABASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((SUPABASE_DIR / "seed.sql").read_text(encoding="utf-8"))


def _reset_state() -> None:
    get_settings.cache_clear()
    data_service.close_pool()
    mock_data.reset()
    conversation_store.reset_memory_store()
    chat_service.reset_client()
    data_service._last_expire_check = 0.0
    settings = get_settings()
    for limiter, limit in (
        (chat_router.limiter, settings.chat_rate_limit_per_minute),
        (orders_router.create_limiter, settings.order_rate_limit_per_hour),
        (orders_router.lookup_limiter, settings.order_lookup_rate_limit_per_minute),
    ):
        limiter.reset()
        limiter.limit = limit


@pytest.fixture(params=["mock", "postgres"])
def backend(request, monkeypatch) -> str:
    for key in ENV_KEYS:
        monkeypatch.setenv(key, "")
    # Test chức năng không vướng giới hạn tốc độ; test riêng bật lại khi cần.
    for key in ("CHAT_RATE_LIMIT_PER_MINUTE", "ORDER_RATE_LIMIT_PER_HOUR", "ORDER_LOOKUP_RATE_LIMIT_PER_MINUTE"):
        monkeypatch.setenv(key, "0")
    if request.param == "postgres":
        params = _pg_params()
        if params is None:
            pytest.skip("Đặt TEST_DATABASE_HOST để chạy test trên PostgreSQL")
        _reset_postgres(params)
        monkeypatch.setenv("DB_HOST", params["host"])
        monkeypatch.setenv("DB_PORT", str(params["port"]))
        monkeypatch.setenv("DB_USER", params["user"])
        monkeypatch.setenv("DB_PASSWORD", params["password"])
        monkeypatch.setenv("DB_DATABASE", params["dbname"])
        monkeypatch.setenv("DB_SSLMODE", "disable")
    _reset_state()
    yield request.param
    _reset_state()


@pytest.fixture
def client(backend) -> TestClient:
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def mock_only(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.setenv(key, "")
    _reset_state()
    yield
    _reset_state()


def order_payload(**overrides) -> dict:
    payload = {
        "customer_name": "Nguyen Van A",
        "phone": "0909009009",
        "address": "123 Nguyen Hue, Quan 1, TP.HCM",
        "items": [{"product_id": "p001", "quantity": 1}],
    }
    payload.update(overrides)
    return payload


def run_sql(sql: str, params: tuple = ()) -> list[tuple]:
    """Chạy SQL trực tiếp trên database test (chỉ dùng trong test chế độ postgres)."""
    params_db = _pg_params()
    conninfo = psycopg.conninfo.make_conninfo(**{k: v for k, v in params_db.items() if v}, sslmode="disable")
    with psycopg.connect(conninfo, autocommit=True) as conn:
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def set_stock(backend: str, product_id: str, stock: int) -> None:
    if backend == "postgres":
        run_sql("update public.products set stock = %s where id = %s", (stock, product_id))
    else:
        mock_data.get_product(product_id)["stock"] = stock


def expire_order_now(backend: str, order_id: str) -> None:
    from datetime import UTC, datetime, timedelta

    if backend == "postgres":
        run_sql("update public.orders set expires_at = now() - interval '1 minute' where id = %s", (order_id,))
    else:
        mock_data.get_order(order_id)["expires_at"] = datetime.now(UTC) - timedelta(minutes=1)


def set_limit(monkeypatch, name: str, value: int) -> None:
    monkeypatch.setenv(name, str(value))
    _reset_state()
