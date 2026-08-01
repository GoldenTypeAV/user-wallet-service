"""Wallet creation and balance retrieval."""

import uuid

from httpx import AsyncClient

from tests.conftest import API_PREFIX


async def test_create_wallet_returns_zero_balance(client: AsyncClient) -> None:
    response = await client.post(f"{API_PREFIX}/wallets")

    assert response.status_code == 201
    body = response.json()
    assert uuid.UUID(body["wallet_id"])
    assert body["balance"] == 0
    assert body["created_at"] and body["updated_at"]


async def test_created_wallets_have_distinct_ids(client: AsyncClient) -> None:
    first = await client.post(f"{API_PREFIX}/wallets")
    second = await client.post(f"{API_PREFIX}/wallets")

    assert first.json()["wallet_id"] != second.json()["wallet_id"]


async def test_get_wallet_returns_current_balance(client: AsyncClient, wallet_id: str) -> None:
    await client.post(
        f"{API_PREFIX}/wallets/{wallet_id}/operation",
        json={"operation_type": "DEPOSIT", "amount": 1000},
    )

    response = await client.get(f"{API_PREFIX}/wallets/{wallet_id}")

    assert response.status_code == 200
    assert response.json()["wallet_id"] == wallet_id
    assert response.json()["balance"] == 1000


async def test_get_unknown_wallet_returns_404(client: AsyncClient) -> None:
    unknown = uuid.uuid4()

    response = await client.get(f"{API_PREFIX}/wallets/{unknown}")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "WALLET_NOT_FOUND"
    assert error["details"]["wallet_id"] == str(unknown)


async def test_get_wallet_with_malformed_uuid_returns_422(client: AsyncClient) -> None:
    response = await client.get(f"{API_PREFIX}/wallets/not-a-uuid")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_unknown_route_uses_the_common_error_envelope(client: AsyncClient) -> None:
    response = await client.get(f"{API_PREFIX}/nope")

    assert response.status_code == 404
    assert "error" in response.json()
