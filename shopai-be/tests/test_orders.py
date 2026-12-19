from concurrent.futures import ThreadPoolExecutor

from tests.conftest import order_payload


def stock_of(client, product_id: str) -> dict:
    return client.get(f"/api/products/{product_id}").json()


def test_create_order_decrements_stock_and_increments_sold(client):
    before = stock_of(client, "p001")
    response = client.post("/api/orders", json=order_payload(items=[{"product_id": "p001", "quantity": 2}]))
    assert response.status_code == 201
    order = response.json()
    assert order["id"] == "OD1004"
    assert order["status"] == "Chờ xác nhận"
    assert order["total_amount"] == before["price"] * 2
    assert order["items"] == [
        {"product_id": "p001", "product_name": before["name"], "quantity": 2, "price": before["price"]}
    ]

    after = stock_of(client, "p001")
    assert after["stock"] == before["stock"] - 2
    assert after["sold_count"] == before["sold_count"] + 2

    second = client.post("/api/orders", json=order_payload())
    assert second.json()["id"] == "OD1005"


def test_duplicate_items_are_merged(client):
    response = client.post(
        "/api/orders",
        json=order_payload(items=[{"product_id": "p003", "quantity": 1}, {"product_id": "p003", "quantity": 2}]),
    )
    assert response.status_code == 201
    assert [(item["product_id"], item["quantity"]) for item in response.json()["items"]] == [("p003", 3)]


def test_out_of_stock_rolls_back_whole_order(client):
    p001_before = stock_of(client, "p001")["stock"]
    p004 = stock_of(client, "p004")
    response = client.post(
        "/api/orders",
        json=order_payload(
            items=[{"product_id": "p001", "quantity": 1}, {"product_id": "p004", "quantity": p004["stock"] + 1}]
        ),
    )
    assert response.status_code == 409
    assert response.json()["detail"] == f"Sản phẩm {p004['name']} chỉ còn {p004['stock']} sản phẩm"
    assert stock_of(client, "p001")["stock"] == p001_before


def test_unknown_product_is_404(client):
    response = client.post("/api/orders", json=order_payload(items=[{"product_id": "p999", "quantity": 1}]))
    assert response.status_code == 404
    assert response.json()["detail"] == "Không tìm thấy sản phẩm p999"


def test_order_validation(client):
    assert client.post("/api/orders", json=order_payload(items=[])).status_code == 422
    assert client.post("/api/orders", json=order_payload(phone="12345")).status_code == 422
    assert client.post("/api/orders", json=order_payload(customer_name=" ")).status_code == 422
    assert (
        client.post("/api/orders", json=order_payload(items=[{"product_id": "p001", "quantity": 0}])).status_code == 422
    )
    assert (
        client.post("/api/orders", json=order_payload(items=[{"product_id": "p001", "quantity": 100}])).status_code
        == 422
    )
    response = client.post("/api/orders", json=order_payload(phone="abc"))
    assert "Số điện thoại không hợp lệ" in response.json()["detail"]
    # Khoảng trắng và dấu chấm trong số điện thoại được bỏ đi.
    ok = client.post("/api/orders", json=order_payload(phone="0909 009.009"))
    assert ok.status_code == 201
    assert ok.json()["phone"] == "0909009009"


def test_retrieve_order_masks_personal_data_without_phone(client):
    masked = client.get("/api/orders/od1001")
    assert masked.status_code == 200
    body = masked.json()
    assert body["id"] == "OD1001"
    assert body["customer_name"] == "N. An"
    assert body["phone"] == "090****001"
    assert body["address"] == "***, TP.HCM"
    assert body["items"]

    full = client.get("/api/orders/OD1001", params={"phone": "0901001001"}).json()
    assert full["phone"] == "0901001001"
    assert full["address"] == "12 Nguyen Trai, Quan 1, TP.HCM"
    assert client.get("/api/orders/OD1001", params={"phone": "+84901001001"}).json()["phone"] == "0901001001"
    assert client.get("/api/orders/OD1001", params={"phone": "0900000000"}).json()["phone"] == "090****001"


def test_retrieve_missing_order(client):
    response = client.get("/api/orders/OD9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Không tìm thấy đơn hàng"


def test_concurrent_orders_never_oversell_or_reuse_ids(client):
    stock = stock_of(client, "p004")["stock"]
    attempts = stock + 5

    def place(_):
        return client.post("/api/orders", json=order_payload(items=[{"product_id": "p004", "quantity": 1}]))

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(place, range(attempts)))

    created = [response.json()["id"] for response in responses if response.status_code == 201]
    assert len(created) == stock
    assert len(set(created)) == stock
    assert sum(response.status_code == 409 for response in responses) == attempts - stock
    assert stock_of(client, "p004")["stock"] == 0
