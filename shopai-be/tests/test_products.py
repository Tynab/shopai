from app.services import mock_data


def test_health(client, backend):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["data_source"] == backend
    assert body["ai"] == "fallback"


def test_list_products_sorted_by_popularity(client):
    body = client.get("/api/products").json()
    assert len(body["products"]) == len(mock_data.PRODUCTS)
    sold = [product["sold_count"] for product in body["products"]]
    assert sold == sorted(sold, reverse=True)
    assert body["categories"][0] == "Tất cả"
    assert set(body["categories"][1:]) == {product["category"] for product in mock_data.PRODUCTS}


def test_postgres_seed_matches_mock_data(client, backend):
    """seed.sql và mock_data.py phải mô tả cùng một catalog."""
    products = {product["id"]: product for product in client.get("/api/products").json()["products"]}
    for expected in mock_data.PRODUCTS:
        actual = products[expected["id"]]
        for key in ("name", "slug", "price", "original_price", "category", "stock", "variants", "tags", "image_url"):
            assert actual[key] == expected[key], (expected["id"], key)
        assert actual["rating"] == expected["rating"]


def test_search_is_accent_insensitive_and_matches_all_words(client):
    def names(search: str) -> list[str]:
        return [p["name"] for p in client.get("/api/products", params={"search": search}).json()["products"]]

    assert names("tai nghe") == ["Tai nghe Bluetooth AirBeat S3"]
    assert names("TAI NGHE") == ["Tai nghe Bluetooth AirBeat S3"]
    assert names("ban phim") == ["Bàn phím cơ KPro Mini"]
    assert names("bàn phím") == ["Bàn phím cơ KPro Mini"]
    # Tag "duoi 500k" có trong dữ liệu: cụm chip "Tai nghe dưới 500k" trên giao diện phải ra kết quả.
    assert names("tai nghe dưới 500k") == ["Tai nghe Bluetooth AirBeat S3"]
    assert names("tai nghe gaming") == []
    assert names("   ") == names("")


def test_filters_and_sorting(client):
    def products(**params):
        return client.get("/api/products", params=params).json()["products"]

    cheap = products(max_price=200000)
    assert cheap and all(product["price"] <= 200000 for product in cheap)

    electronics = products(category="Điện tử")
    assert electronics and all(product["category"] == "Điện tử" for product in electronics)
    assert products(category="Tất cả") == products()

    asc = [product["price"] for product in products(sort="price_asc")]
    assert asc == sorted(asc)
    desc = [product["price"] for product in products(sort="price_desc")]
    assert desc == sorted(desc, reverse=True)
    ratings = [product["rating"] for product in products(sort="rating")]
    assert ratings == sorted(ratings, reverse=True)


def test_invalid_query_is_rejected_in_vietnamese_friendly_format(client):
    response = client.get("/api/products", params={"sort": "random"})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert client.get("/api/products", params={"max_price": -1}).status_code == 422
    assert client.get("/api/products", params={"search": "x" * 101}).status_code == 422


def test_retrieve_product_by_id_or_slug(client):
    by_id = client.get("/api/products/p002")
    assert by_id.status_code == 200
    by_slug = client.get(f"/api/products/{by_id.json()['slug']}")
    assert by_slug.json() == by_id.json()

    missing = client.get("/api/products/khong-ton-tai")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Không tìm thấy sản phẩm"


def test_database_errors_become_503(client, monkeypatch):
    import psycopg

    from app.services import data_service

    def broken(*args, **kwargs):
        raise psycopg.errors.InternalError("prepared statement does not exist")

    monkeypatch.setattr(data_service, "list_products", broken)
    response = client.get("/api/products")
    assert response.status_code == 503
    assert "Cơ sở dữ liệu" in response.json()["detail"]


def test_liveness_does_not_touch_database(client):
    assert client.get("/api/live").json() == {"status": "ok"}


def test_cors_preflight_allows_frontend_origins_and_idempotency_header(client):
    for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
        response = client.options(
            "/api/orders",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,idempotency-key",
            },
        )
        assert response.status_code == 200, origin
        assert response.headers["access-control-allow-origin"] == origin
    blocked = client.options(
        "/api/orders",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in blocked.headers
