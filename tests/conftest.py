"""Fixtures. The suite runs against the real ``wallet_test`` database - the
concurrency tests are about actual row locks."""

from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import engine, session_factory
from app.main import app

PROJECT_ROOT = Path(__file__).resolve().parents[1]
API_PREFIX = "/api/v1"


@pytest.fixture(scope="session", autouse=True)
def _apply_migrations() -> None:
    """Bring the test database up to head.

    Migrations rather than ``metadata.create_all``, so the schema they produce
    gets checked too.
    """
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    command.upgrade(config, "head")


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engine() -> AsyncIterator[None]:
    """Close the pool before the event loop goes away."""
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _clean_database() -> None:
    """Start every test from an empty schema."""
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE operations, wallets CASCADE"))


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """HTTP client talking to the ASGI app in-process."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Session for asserting directly against the database."""
    async with session_factory() as session:
        yield session


@pytest.fixture
async def wallet_id(client: AsyncClient) -> str:
    """UUID of a freshly created, empty wallet."""
    response = await client.post(f"{API_PREFIX}/wallets")
    assert response.status_code == 201, response.text
    wallet: str = response.json()["wallet_id"]
    return wallet


@pytest.fixture
def funded_wallet(client: AsyncClient) -> Callable[[int], Awaitable[str]]:
    """Factory creating a wallet preloaded with the requested balance."""

    async def _funded_wallet(balance: int) -> str:
        response = await client.post(f"{API_PREFIX}/wallets")
        assert response.status_code == 201, response.text
        wallet: str = response.json()["wallet_id"]

        if balance:
            deposit = await client.post(
                f"{API_PREFIX}/wallets/{wallet}/operation",
                json={"operation_type": "DEPOSIT", "amount": balance},
            )
            assert deposit.status_code == 200, deposit.text
        return wallet

    return _funded_wallet
