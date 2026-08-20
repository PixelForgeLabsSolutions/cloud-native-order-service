import pytest

PAYLOAD = {
    "customer": {"email": "client@example.com", "full_name": "Ivan Petrov"},
    "items": [
        {
            "product_id": "3a4f2c9e-1b2d-4e5f-8a9b-0c1d2e3f4a5b",
            "product_name": "Lash extensions classic",
            "quantity": 2,
            "unit_price": "1500.00",
        },
        {
            "product_id": "6b7c8d9e-0f1a-4b3c-5d6e-7f8a9b0c1d2e",
            "product_name": "Volume lash set",
            "quantity": 1,
            "unit_price": "2500.00",
        },
    ],
    "source": "api",
}


@pytest.mark.asyncio
async def test_liveness(client):
    resp = await client.get("/api/v1/healthz/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "alive"


@pytest.mark.asyncio
async def test_root_returns_service_info(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "service" in resp.json()


@pytest.mark.asyncio
async def test_metrics_endpoint(client):
    resp = await client.get("/api/v1/metrics")
    assert resp.status_code == 200
    assert "http_requests_total" in resp.text


@pytest.mark.asyncio
async def test_create_order(client):
    resp = await client.post("/api/v1/orders/", json=PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "pending"
    assert body["total_amount"] == "5500.00"
    assert len(body["items"]) == 2
    return body["id"]


@pytest.mark.asyncio
async def test_get_order(client):
    order_id = await test_create_order(client)
    resp = await client.get(f"/api/v1/orders/{order_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == order_id


@pytest.mark.asyncio
async def test_get_missing_order_returns_404(client):
    import uuid

    resp = await client.get(f"/api/v1/orders/{uuid.uuid4()}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_order_status(client):
    order_id = await test_create_order(client)
    resp = await client.patch(f"/api/v1/orders/{order_id}", json={"status": "processing"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "processing"


@pytest.mark.asyncio
async def test_update_order_invalid_status_returns_422(client):
    order_id = await test_create_order(client)
    resp = await client.patch(f"/api/v1/orders/{order_id}", json={"status": "bogus"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_orders_with_status_filter(client):
    await test_create_order(client)
    resp = await client.get("/api/v1/orders/?status=pending")
    assert resp.status_code == 200
    orders = resp.json()
    assert len(orders) >= 1
    assert all(order["status"] == "pending" for order in orders)


@pytest.mark.asyncio
async def test_validation_error_on_empty_items(client):
    payload = dict(PAYLOAD)
    payload["items"] = []
    resp = await client.post("/api/v1/orders/", json=payload)
    assert resp.status_code == 422
