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
        conn.execute((SUPABASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((SUPABASE_DIR / "seed.sql").read_text(encoding="utf-8"))


def _reset_state() -> None:
    get_settings.cache_clear()
    data_service.close_pool()
    mock_data.reset()
    conversation_store.reset_memory_store()
    chat_service.reset_client()
    chat_router.limiter.reset()
    chat_router.limiter.limit = get_settings().chat_rate_limit_per_minute


@pytest.fixture(params=["mock", "postgres"])
def backend(request, monkeypatch) -> str:
    for key in ENV_KEYS:
        monkeypatch.setenv(key, "")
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
