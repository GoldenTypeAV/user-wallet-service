"""Behaviour under concurrent load on the same wallet.

A read-modify-write implementation passes the rest of the suite and fails here.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Operation
from tests.conftest import API_PREFIX


def operation_url(wallet_id: str) -> str:
    return f"{API_PREFIX}/wallets/{wallet_id}/operation"


async def send_operations(
    client: AsyncClient,
    wallet_id: str,
    operations: list[tuple[str, int]],
) -> list[Response]:
    """Fire every operation at the same wallet simultaneously."""
    return await asyncio.gather(
        *(
            client.post(
                operation_url(wallet_id),
                json={"operation_type": operation_type, "amount": amount},
            )
            for operation_type, amount in operations
        )
    )


async def read_balance(client: AsyncClient, wallet_id: str) -> int:
    response = await client.get(f"{API_PREFIX}/wallets/{wallet_id}")
    assert response.status_code == 200, response.text
    balance: int = response.json()["balance"]
    return balance


async def count_ledger_entries(db_session: AsyncSession, wallet_id: str) -> int:
    stmt = (
        select(func.count())
        .select_from(Operation)
        .where(Operation.wallet_id == uuid.UUID(wallet_id))
    )
    return (await db_session.execute(stmt)).scalar_one()


async def test_concurrent_deposits_are_all_applied(
    client: AsyncClient,
    db_session: AsyncSession,
    wallet_id: str,
) -> None:
    """No lost updates: 50 simultaneous deposits of 10 must add up to 500."""
    responses = await send_operations(client, wallet_id, [("DEPOSIT", 10)] * 50)

    assert [response.status_code for response in responses] == [200] * 50
    assert await read_balance(client, wallet_id) == 500
    assert await count_ledger_entries(db_session, wallet_id) == 50


async def test_concurrent_withdrawals_within_balance_all_succeed(
    client: AsyncClient,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    """30 simultaneous withdrawals covered by the balance must drain it exactly."""
    wallet_id = await funded_wallet(300)

    responses = await send_operations(client, wallet_id, [("WITHDRAW", 10)] * 30)

    assert [response.status_code for response in responses] == [200] * 30
    assert await read_balance(client, wallet_id) == 0


async def test_oversubscribed_withdrawals_never_overdraw(
    client: AsyncClient,
    db_session: AsyncSession,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    """40 simultaneous withdrawals of 10 against a balance of 100: 10 pass, 30 get 409."""
    wallet_id = await funded_wallet(100)

    responses = await send_operations(client, wallet_id, [("WITHDRAW", 10)] * 40)

    statuses = [response.status_code for response in responses]
    assert statuses.count(200) == 10
    assert statuses.count(409) == 30
    assert set(statuses) == {200, 409}

    assert await read_balance(client, wallet_id) == 0
    # 10 accepted withdrawals plus the deposit that funded the wallet.
    assert await count_ledger_entries(db_session, wallet_id) == 11


async def test_mixed_concurrent_operations_keep_the_balance_consistent(
    client: AsyncClient,
    db_session: AsyncSession,
    funded_wallet: Callable[[int], Awaitable[str]],
) -> None:
    """Interleaved deposits and withdrawals sum up exactly.

    The starting balance covers every withdrawal, so the result does not depend
    on the order they interleave in.
    """
    wallet_id = await funded_wallet(1000)
    operations: list[tuple[str, int]] = [("DEPOSIT", 25)] * 20 + [("WITHDRAW", 40)] * 20

    responses = await send_operations(client, wallet_id, operations)

    assert [response.status_code for response in responses] == [200] * 40
    expected = 1000 + 20 * 25 - 20 * 40
    assert await read_balance(client, wallet_id) == expected
    assert await count_ledger_entries(db_session, wallet_id) == 41  # + the initial deposit


async def test_ledger_replays_to_the_final_balance(
    client: AsyncClient,
    db_session: AsyncSession,
    wallet_id: str,
) -> None:
    """Replaying the ledger gives the current balance, even under races."""
    operations: list[tuple[str, int]] = [("DEPOSIT", 100)] * 20 + [("WITHDRAW", 30)] * 20

    await send_operations(client, wallet_id, operations)

    stmt = select(Operation).where(Operation.wallet_id == uuid.UUID(wallet_id))
    ledger = (await db_session.execute(stmt)).scalars().all()
    replayed = sum(entry.operation_type.sign * entry.amount for entry in ledger)

    assert replayed == await read_balance(client, wallet_id)
    assert replayed >= 0


async def test_concurrent_operations_on_different_wallets_are_independent(
    client: AsyncClient,
) -> None:
    """Locking one wallet must not affect operations on another."""
    created = await asyncio.gather(*(client.post(f"{API_PREFIX}/wallets") for _ in range(5)))
    wallet_ids = [response.json()["wallet_id"] for response in created]

    await asyncio.gather(
        *(
            client.post(
                operation_url(wallet_id),
                json={"operation_type": "DEPOSIT", "amount": 100},
            )
            for wallet_id in wallet_ids
            for _ in range(10)
        )
    )

    balances = await asyncio.gather(*(read_balance(client, wallet_id) for wallet_id in wallet_ids))
    assert balances == [1000] * 5
