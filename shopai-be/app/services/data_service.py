"""Truy cập dữ liệu: PostgreSQL (Supabase hoặc server bất kỳ) nếu đã cấu hình, ngược lại dùng dữ liệu mẫu."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings
from app.schemas.order import CreateOrderRequest
from app.schemas.product import ProductSort
from app.services import mock_data
from app.text import matches_search

logger = logging.getLogger(__name__)

ALL_CATEGORIES = "Tất cả"
NEW_ORDER_STATUS = "Chờ xác nhận"
# Khóa tư vấn (advisory lock) để hai đơn tạo cùng lúc không lấy trùng mã ODxxxx.
_ORDER_ID_LOCK_KEY = 7_423_001

PRODUCT_COLUMNS = """
  id, name, slug, description, price, original_price, category, rating,
  sold_count, stock, image_url, variants, tags
"""

_SORT_SQL = {
    ProductSort.POPULAR: "sold_count desc, id asc",
    ProductSort.PRICE_ASC: "price asc, id asc",
    ProductSort.PRICE_DESC: "price desc, id asc",
    ProductSort.RATING: "rating desc, sold_count desc, id asc",
}

_SORT_KEY = {
    ProductSort.POPULAR: lambda p: (-p["sold_count"], p["id"]),
    ProductSort.PRICE_ASC: lambda p: (p["price"], p["id"]),
    ProductSort.PRICE_DESC: lambda p: (-p["price"], p["id"]),
    ProductSort.RATING: lambda p: (-p["rating"], -p["sold_count"], p["id"]),
}


class OrderError(Exception):
    """Lỗi nghiệp vụ khi tạo đơn; message hiển thị được cho khách."""


class ProductNotFoundError(OrderError):
    pass


class OutOfStockError(OrderError):
    pass


_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def postgres_enabled() -> bool:
    return get_settings().postgres_enabled


def _conninfo() -> str:
    settings = get_settings()
    params: dict[str, object] = {
        "host": settings.db_host,
        "port": settings.db_port,
        "user": settings.db_user,
        "dbname": settings.db_database,
        "connect_timeout": 10,
        "application_name": "shopai-be",
    }
    if settings.db_password:
        params["password"] = settings.db_password
    if settings.db_sslmode:
        params["sslmode"] = settings.db_sslmode
    return psycopg.conninfo.make_conninfo(**params)


def _get_pool() -> ConnectionPool:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(
                _conninfo(),
                min_size=0,
                max_size=get_settings().db_pool_max_size,
                kwargs={"row_factory": dict_row},
                timeout=10,
                check=ConnectionPool.check_connection,
                open=True,
            )
        return _pool


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    with _get_pool().connection() as conn:
        yield conn


def check_database() -> bool:
    if not postgres_enabled():
        return True
    try:
        with connect() as conn:
            conn.execute("select 1")
        return True
    except Exception:  # noqa: BLE001 - health check chỉ cần biết sống hay chết
        logger.exception("Database health check failed")
        return False


def _normalize_product(row: dict) -> dict:
    product = dict(row)
    product["rating"] = float(product.get("rating") or 0)
    product["variants"] = list(product.get("variants") or [])
    product["tags"] = list(product.get("tags") or [])
    return product


def _normalize_order(row: dict, items: list[dict]) -> dict:
    created_at = row.get("created_at")
    if isinstance(created_at, datetime):
        created_at = created_at.isoformat()

    return {
        "id": row["id"],
        "customer_name": row["customer_name"],
        "phone": row["phone"],
        "address": row["address"],
        "status": row["status"],
        "total_amount": row["total_amount"],
        "items": [dict(item) for item in items],
        "created_at": created_at or datetime.now(UTC).isoformat(),
    }


def _apply_filters(
    products: list[dict],
    search: str | None,
    category: str | None,
    max_price: int | None,
    sort: ProductSort,
) -> list[dict]:
    filtered = [
        product
        for product in products
        if (not category or category == ALL_CATEGORIES or product["category"] == category)
        and (max_price is None or product["price"] <= max_price)
        and matches_search(product, search or "")
    ]
    return sorted(filtered, key=_SORT_KEY[sort])


def list_products(
    search: str | None = None,
    category: str | None = None,
    max_price: int | None = None,
    sort: ProductSort = ProductSort.POPULAR,
) -> list[dict]:
    if not postgres_enabled():
        with mock_data.LOCK:
            products = [dict(product) for product in mock_data.PRODUCTS]
        return _apply_filters(products, search, category, max_price, sort)

    category_filter = None if not category or category == ALL_CATEGORIES else category
    with connect() as conn:
        rows = conn.execute(
            f"""
            select {PRODUCT_COLUMNS}
            from public.products
            where (%(category)s::text is null or category = %(category)s::text)
              and (%(max_price)s::integer is null or price <= %(max_price)s::integer)
            order by {_SORT_SQL[sort]}
            """,
            {"category": category_filter, "max_price": max_price},
        ).fetchall()
    # Tìm kiếm không dấu làm ở tầng ứng dụng để giống hệt chế độ dữ liệu mẫu
    # (catalog demo nhỏ; catalog lớn nên dùng unaccent + full text search của PostgreSQL).
    return _apply_filters([_normalize_product(row) for row in rows], search, None, None, sort)


def get_categories() -> list[str]:
    if not postgres_enabled():
        with mock_data.LOCK:
            return sorted({product["category"] for product in mock_data.PRODUCTS})

    with connect() as conn:
        rows = conn.execute("select distinct category from public.products order by category asc").fetchall()
    return [row["category"] for row in rows]


def get_product(product_id_or_slug: str) -> dict | None:
    if not postgres_enabled():
        with mock_data.LOCK:
            product = mock_data.get_product(product_id_or_slug)
            return dict(product) if product else None

    with connect() as conn:
        row = conn.execute(
            f"""
            select {PRODUCT_COLUMNS}
            from public.products
            where id = %s or slug = %s
            order by (id = %s) desc
            limit 1
            """,
            (product_id_or_slug, product_id_or_slug, product_id_or_slug),
        ).fetchone()
    return _normalize_product(row) if row else None


def list_faqs() -> list[dict]:
    if not postgres_enabled():
        return [dict(faq) for faq in mock_data.FAQS]

    with connect() as conn:
        return conn.execute(
            "select id, category, question, answer from public.faqs order by category asc, id asc"
        ).fetchall()


def _get_order_items(conn: psycopg.Connection, order_id: str) -> list[dict]:
    return conn.execute(
        """
        select
          oi.product_id,
          coalesce(p.name, oi.product_id) as product_name,
          oi.quantity,
          oi.price
        from public.order_items oi
        left join public.products p on p.id = oi.product_id
        where oi.order_id = %s
        order by oi.id asc
        """,
        (order_id,),
    ).fetchall()


def get_order(order_id: str) -> dict | None:
    order_id = order_id.strip()
    if not postgres_enabled():
        with mock_data.LOCK:
            order = mock_data.get_order(order_id)
            return _normalize_order(order, order["items"]) if order else None

    with connect() as conn:
        order = conn.execute(
            """
            select id, customer_name, phone, address, status, total_amount, created_at
            from public.orders
            where upper(id) = upper(%s)
            limit 1
            """,
            (order_id,),
        ).fetchone()
        if not order:
            return None
        return _normalize_order(order, _get_order_items(conn, order["id"]))


def _merge_items(payload: CreateOrderRequest) -> dict[str, int]:
    """Gộp các dòng trùng sản phẩm (bảng order_items có unique (order_id, product_id))."""
    merged: dict[str, int] = {}
    for item in payload.items:
        merged[item.product_id] = merged.get(item.product_id, 0) + item.quantity
    return merged


def create_order(payload: CreateOrderRequest) -> dict:
    if not postgres_enabled():
        return _create_mock_order(payload)

    quantities = _merge_items(payload)
    with connect() as conn, conn.transaction():
        order_items = []
        # Sắp theo mã để hai đơn cùng lúc luôn khóa các dòng sản phẩm theo cùng thứ tự (tránh deadlock).
        for product_id, quantity in sorted(quantities.items()):
            # Trừ tồn kho nguyên tử: chỉ thành công khi còn đủ hàng.
            row = conn.execute(
                """
                update public.products
                set stock = stock - %(quantity)s,
                    sold_count = sold_count + %(quantity)s,
                    updated_at = now()
                where id = %(id)s and stock >= %(quantity)s
                returning id, name, price
                """,
                {"id": product_id, "quantity": quantity},
            ).fetchone()
            if row is None:
                existing = conn.execute(
                    "select name, stock from public.products where id = %s", (product_id,)
                ).fetchone()
                if existing is None:
                    raise ProductNotFoundError(f"Không tìm thấy sản phẩm {product_id}")
                raise OutOfStockError(f"Sản phẩm {existing['name']} chỉ còn {existing['stock']} sản phẩm")
            order_items.append(
                {
                    "product_id": row["id"],
                    "product_name": row["name"],
                    "quantity": quantity,
                    "price": row["price"],
                }
            )

        total_amount = sum(item["price"] * item["quantity"] for item in order_items)
        conn.execute("select pg_advisory_xact_lock(%s)", (_ORDER_ID_LOCK_KEY,))
        next_number = conn.execute(
            """
            select coalesce(max((substring(id from '^OD([0-9]+)$'))::integer), 1000) + 1 as next_number
            from public.orders
            where id ~ '^OD[0-9]+$'
            """
        ).fetchone()["next_number"]
        order = conn.execute(
            """
            insert into public.orders (id, customer_name, phone, address, status, total_amount)
            values (%s, %s, %s, %s, %s, %s)
            returning id, customer_name, phone, address, status, total_amount, created_at
            """,
            (
                f"OD{next_number}",
                payload.customer_name,
                payload.phone,
                payload.address,
                NEW_ORDER_STATUS,
                total_amount,
            ),
        ).fetchone()
        with conn.cursor() as cur:
            cur.executemany(
                """
                insert into public.order_items (order_id, product_id, quantity, price)
                values (%s, %s, %s, %s)
                """,
                [(order["id"], item["product_id"], item["quantity"], item["price"]) for item in order_items],
            )
        return _normalize_order(order, order_items)


def _create_mock_order(payload: CreateOrderRequest) -> dict:
    quantities = _merge_items(payload)
    with mock_data.LOCK:
        products = []
        for product_id, quantity in quantities.items():
            product = next((p for p in mock_data.PRODUCTS if p["id"] == product_id), None)
            if product is None:
                raise ProductNotFoundError(f"Không tìm thấy sản phẩm {product_id}")
            if quantity > product["stock"]:
                raise OutOfStockError(f"Sản phẩm {product['name']} chỉ còn {product['stock']} sản phẩm")
            products.append((product, quantity))

        order_items = []
        for product, quantity in products:
            product["stock"] -= quantity
            product["sold_count"] += quantity
            order_items.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "quantity": quantity,
                    "price": product["price"],
                }
            )

        numbers = [int(order["id"][2:]) for order in mock_data.ORDERS if order["id"][2:].isdigit()]
        order = {
            "id": f"OD{max(numbers, default=1000) + 1}",
            "customer_name": payload.customer_name,
            "phone": payload.phone,
            "address": payload.address,
            "status": NEW_ORDER_STATUS,
            "total_amount": sum(item["price"] * item["quantity"] for item in order_items),
            "items": order_items,
            "created_at": datetime.now(UTC).isoformat(),
        }
        mock_data.ORDERS.append(order)
        return _normalize_order(order, order_items)
