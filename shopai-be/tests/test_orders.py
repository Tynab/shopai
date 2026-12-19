from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services import data_service
from tests.conftest import expire_order_now, order_payload, set_limit, set_stock

PII_FIELDS = {"customer_name", "phone", "address"}


def product(client, product_id: str) -> dict:
    return client.get(f"/api/products/{product_id}").json()


def test_create_order_decrements_stock_and_increments_sold(client):
    before = product(client, "p001")
    response = client.post("/api/orders", json=order_payload(items=[{"product_id": "p001", "quantity": 2}]))
    assert response.status_code == 201
    order = response.json()
    assert order["id"] == "OD1004"
    assert order["status"] == "Chờ xác nhận"
    assert order["total_amount"] == before["price"] * 2
    assert order["items"] == [
        {"product_id": "p001", "product_name": before["name"], "quantity": 2, "price": before["price"]}
    ]

    after = product(client, "p001")
    assert after["stock"] == before["stock"] - 2
    assert after["sold_count"] == before["sold_count"] + 2

    assert client.post("/api/orders", json=order_payload()).json()["id"] == "OD1005"


def test_duplicate_items_are_merged(client):
    response = client.post(
        "/api/orders",
        json=order_payload(items=[{"product_id": "p003", "quantity": 1}, {"product_id": "p003", "quantity": 2}]),
    )
    assert response.status_code == 201
    assert [(item["product_id"], item["quantity"]) for item in response.json()["items"]] == [("p003", 3)]


def test_quantity_caps_apply_after_merging(client):
    # Trước đây 99 + 51 dòng trùng thành 150 sản phẩm trong một đơn.
    split = order_payload(items=[{"product_id": "p003", "quantity": 6}, {"product_id": "p003", "quantity": 5}])
    response = client.post("/api/orders", json=split)
    assert response.status_code == 422
    assert "tối đa 10 sản phẩm p003" in response.json()["detail"]

    many = order_payload(items=[{"product_id": f"p00{i}", "quantity": 10} for i in range(1, 5)])
    response = client.post("/api/orders", json=many)
    assert response.status_code == 422
    assert "tối đa 30 sản phẩm" in response.json()["detail"]
    assert product(client, "p001")["stock"] == 86


def test_out_of_stock_rolls_back_whole_order(client, backend):
    set_stock(backend, "p004", 2)
    p001_before = product(client, "p001")["stock"]
    response = client.post(
        "/api/orders",
        json=order_payload(items=[{"product_id": "p001", "quantity": 1}, {"product_id": "p004", "quantity": 3}]),
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Sản phẩm Đồng hồ thông minh FitNow Lite chỉ còn 2 sản phẩm"
    assert product(client, "p001")["stock"] == p001_before


def test_unknown_product_is_404(client):
    response = client.post("/api/orders", json=order_payload(items=[{"product_id": "p999", "quantity": 1}]))
    assert response.status_code == 404
    assert response.json()["detail"] == "Không tìm thấy sản phẩm p999"


@pytest.mark.parametrize(
    "overrides",
    [
        {"items": []},
        {"phone": "12345"},
        {"phone": "+840901234567"},
        {"customer_name": " "},
        {"items": [{"product_id": "p001", "quantity": 0}]},
        {"items": [{"product_id": "p001", "quantity": 100}]},
    ],
)
def test_order_validation(client, overrides):
    assert client.post("/api/orders", json=order_payload(**overrides)).status_code == 422


@pytest.mark.parametrize(("raw", "stored"), [("0909 009.009", "0909009009"), ("+84 909-009-009", "0909009009")])
def test_phone_is_stored_in_one_canonical_form(client, raw, stored):
    response = client.post("/api/orders", json=order_payload(phone=raw))
    assert response.status_code == 201
    assert response.json()["phone"] == stored


def test_public_order_view_has_no_personal_data(client):
    response = client.get("/api/orders/od1001")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "OD1001"
    assert body["status"] == "Đang giao"
    assert body["items"]
    assert not PII_FIELDS & body.keys()
    # Số điện thoại không còn được nhận qua query string (sẽ lọt vào log).
    assert not PII_FIELDS & client.get("/api/orders/OD1001", params={"phone": "0901001001"}).json().keys()


def test_lookup_requires_matching_phone_and_hides_which_part_is_wrong(client):
    ok = client.post("/api/orders/lookup", json={"order_id": "od1001", "phone": "+84 901 001 001"})
    assert ok.status_code == 200
    assert ok.json()["phone"] == "0901001001"
    assert ok.json()["address"] == "12 Nguyen Trai, Quan 1, TP.HCM"

    wrong_phone = client.post("/api/orders/lookup", json={"order_id": "OD1001", "phone": "0900000000"})
    missing = client.post("/api/orders/lookup", json={"order_id": "OD9999", "phone": "0901001001"})
    assert wrong_phone.status_code == missing.status_code == 404
    assert wrong_phone.json() == missing.json() == {"detail": "Không tìm thấy đơn hàng"}


def test_lookup_is_rate_limited(client, monkeypatch):
    set_limit(monkeypatch, "ORDER_LOOKUP_RATE_LIMIT_PER_MINUTE", 3)
    codes = [
        client.post("/api/orders/lookup", json={"order_id": "OD1002", "phone": f"090200{i:04d}"}).status_code
        for i in range(5)
    ]
    assert codes == [404, 404, 404, 429, 429]
    assert client.get("/api/orders/OD1002").status_code == 429


def test_order_creation_is_rate_limited_per_ip_and_phone(client, monkeypatch):
    set_limit(monkeypatch, "ORDER_RATE_LIMIT_PER_HOUR", 2)
    codes = [client.post("/api/orders", json=order_payload()).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


def test_retrieve_missing_order(client):
    response = client.get("/api/orders/OD9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Không tìm thấy đơn hàng"


def test_idempotency_key_returns_same_order_once(client):
    stock = product(client, "p001")["stock"]
    headers = {"Idempotency-Key": "checkout-123456"}
    first = client.post("/api/orders", json=order_payload(), headers=headers)
    second = client.post("/api/orders", json=order_payload(), headers=headers)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert product(client, "p001")["stock"] == stock - 1

    other_phone = client.post("/api/orders", json=order_payload(phone="0911111111"), headers=headers)
    assert other_phone.status_code == 409
    assert client.post("/api/orders", json=order_payload(), headers={"Idempotency-Key": "x"}).status_code == 422


def test_concurrent_requests_with_same_idempotency_key_create_one_order(client):
    stock = product(client, "p002")["stock"]
    payload = order_payload(items=[{"product_id": "p002", "quantity": 1}])

    def place(_):
        return client.post("/api/orders", json=payload, headers={"Idempotency-Key": "same-key-0001"})

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(place, range(6)))
    assert {response.json()["id"] for response in responses} == {"OD1004"}
    assert sorted(response.status_code for response in responses) == [200] * 5 + [201]
    assert product(client, "p002")["stock"] == stock - 1


def test_expired_pending_orders_release_stock(client, backend):
    stock = product(client, "p001")["stock"]
    order_id = client.post("/api/orders", json=order_payload(items=[{"product_id": "p001", "quantity": 3}])).json()[
        "id"
    ]
    assert product(client, "p001")["stock"] == stock - 3

    assert data_service.expire_orders() == 0
    expire_order_now(backend, order_id)
    assert data_service.expire_orders() == 1
    assert data_service.expire_orders() == 0
    assert client.get(f"/api/orders/{order_id}").json()["status"] == "Đã hủy"
    assert product(client, "p001")["stock"] == stock
    # Đơn mẫu không có hạn giữ hàng nên không bị hủy.
    assert client.get("/api/orders/OD1002").json()["status"] == "Chờ xác nhận"


def test_hold_can_be_disabled(client, backend, monkeypatch):
    set_limit(monkeypatch, "ORDER_HOLD_HOURS", 0)
    order_id = client.post("/api/orders", json=order_payload()).json()["id"]
    assert data_service.expire_orders() == 0
    assert client.get(f"/api/orders/{order_id}").json()["status"] == "Chờ xác nhận"


def test_concurrent_orders_never_oversell_or_reuse_ids(client, backend):
    set_stock(backend, "p004", 5)
    attempts = 12

    def place(_):
        return client.post("/api/orders", json=order_payload(items=[{"product_id": "p004", "quantity": 1}]))

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(place, range(attempts)))

    created = [response.json()["id"] for response in responses if response.status_code == 201]
    assert len(created) == 5
    assert len(set(created)) == 5
    assert sum(response.status_code == 409 for response in responses) == attempts - 5
    assert product(client, "p004")["stock"] == 0
