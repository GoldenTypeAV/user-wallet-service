"""Deposit and withdrawal endpoint behaviour."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_OPERATION_AMOUNT
from app.models import Operation
from tests.conftest import API_PREFIX


def operation_url(wallet_id: str) -> str:
    return f"{API_PREFIX}/wallets/{wallet_id}/operation"


async def test_deposit_increases_balance(client: AsyncClient, wallet_id: str) -> None:
    response = await client.post(
        operation_url(wallet_id),
        json={"operation_type": "DEPOSIT", "amount": 1000},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["wallet_id"] == wallet_id
    assert body["operation_type"] == "DEPOSIT"
    assert body["amount"] == 1000
    assert body["balance"] == 1000
    assert uuid.UUID(body["operation_id"])


async def test_withdraw_decreases_balance(
    client: AsyncClient,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    wallet_id = await funded_wallet(1000)

    response = await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 400},
    )

    assert response.status_code == 200
    assert response.json()["balance"] == 600


async def test_sequential_operations_accumulate(client: AsyncClient, wallet_id: str) -> None:
    amounts = [
        ("DEPOSIT", 500),
        ("DEPOSIT", 250),
        ("WITHDRAW", 300),
        ("DEPOSIT", 50),
        ("WITHDRAW", 500),
    ]

    for operation_type, amount in amounts:
        response = await client.post(
            operation_url(wallet_id),
            json={"operation_type": operation_type, "amount": amount},
        )
        assert response.status_code == 200, response.text

    balance = await client.get(f"{API_PREFIX}/wallets/{wallet_id}")
    assert balance.json()["balance"] == 0


async def test_withdraw_more_than_balance_is_rejected(
    client: AsyncClient,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    wallet_id = await funded_wallet(100)

    response = await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 101},
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "INSUFFICIENT_FUNDS"
    assert error["details"] == {
        "wallet_id": wallet_id,
        "balance": 100,
        "requested": 101,
    }

    unchanged = await client.get(f"{API_PREFIX}/wallets/{wallet_id}")
    assert unchanged.json()["balance"] == 100


async def test_withdraw_exactly_the_balance_is_allowed(
    client: AsyncClient,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    wallet_id = await funded_wallet(100)

    response = await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 100},
    )

    assert response.status_code == 200
    assert response.json()["balance"] == 0


async def test_withdraw_from_empty_wallet_is_rejected(
    client: AsyncClient,
    wallet_id: str,
) -> None:
    response = await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_FUNDS"


@pytest.mark.parametrize("operation_type", ["DEPOSIT", "WITHDRAW"])
async def test_operation_on_unknown_wallet_returns_404(
    client: AsyncClient,
    operation_type: str,
) -> None:
    unknown = uuid.uuid4()

    response = await client.post(
        operation_url(str(unknown)),
        json={"operation_type": operation_type, "amount": 100},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WALLET_NOT_FOUND"


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        ({"operation_type": "DEPOSIT", "amount": 0}, "zero amount"),
        ({"operation_type": "DEPOSIT", "amount": -100}, "negative amount"),
        ({"operation_type": "DEPOSIT", "amount": 10.5}, "fractional amount"),
        ({"operation_type": "DEPOSIT", "amount": 100.0}, "float instead of int"),
        ({"operation_type": "DEPOSIT", "amount": "100"}, "numeric string"),
        ({"operation_type": "DEPOSIT", "amount": None}, "null amount"),
        ({"operation_type": "DEPOSIT"}, "missing amount"),
        ({"amount": 100}, "missing operation type"),
        ({"operation_type": "TRANSFER", "amount": 100}, "unsupported operation type"),
        ({"operation_type": "deposit", "amount": 100}, "wrong case operation type"),
        ({"operation_type": "DEPOSIT", "amount": MAX_OPERATION_AMOUNT + 1}, "above the cap"),
        ({"operation_type": "DEPOSIT", "amount": 100, "extra": 1}, "unexpected field"),
    ],
)
async def test_invalid_payload_is_rejected(
    client: AsyncClient,
    wallet_id: str,
    payload: dict[str, Any],
    reason: str,
) -> None:
    response = await client.post(operation_url(wallet_id), json=payload)

    assert response.status_code == 422, f"{reason} should be rejected: {response.text}"
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    untouched = await client.get(f"{API_PREFIX}/wallets/{wallet_id}")
    assert untouched.json()["balance"] == 0


async def test_successful_operation_is_recorded_in_the_ledger(
    client: AsyncClient,
    db_session: AsyncSession,
    wallet_id: str,
) -> None:
    await client.post(
        operation_url(wallet_id),
        json={"operation_type": "DEPOSIT", "amount": 700},
    )
    await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 200},
    )

    stmt = (
        select(Operation)
        .where(Operation.wallet_id == uuid.UUID(wallet_id))
        .order_by(Operation.created_at)
    )
    ledger = (await db_session.execute(stmt)).scalars().all()

    entries = [(entry.operation_type.value, entry.amount, entry.balance_after) for entry in ledger]
    assert entries == [
        ("DEPOSIT", 700, 700),
        ("WITHDRAW", 200, 500),
    ]


async def test_rejected_operation_leaves_no_ledger_entry(
    client: AsyncClient,
    db_session: AsyncSession,
    wallet_id: str,
) -> None:
    await client.post(
        operation_url(wallet_id),
        json={"operation_type": "WITHDRAW", "amount": 50},
    )

    stmt = select(Operation).where(Operation.wallet_id == uuid.UUID(wallet_id))
    ledger = (await db_session.execute(stmt)).scalars().all()

    assert ledger == []
