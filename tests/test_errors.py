"""Failure paths of the error contract itself."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_wallet_service
from app.db.session import engine, get_session
from app.main import app, lifespan
from tests.conftest import API_PREFIX


class BrokenService:
    """Service layer that fails the way a bug would."""

    async def create_wallet(self) -> None:
        raise RuntimeError("boom")


class BrokenSession:
    """Session whose queries fail, as they would with the database down."""

    async def execute(self, *args: Any, **kwargs: Any) -> None:
        raise OSError("connection refused")


@pytest.fixture
async def client_keeping_server_errors() -> AsyncIterator[AsyncClient]:
    """Client that returns 5xx responses instead of re-raising them.

    Starlette re-raises unhandled exceptions once the handler has produced a
    response.
    """
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client


async def test_unexpected_error_returns_an_opaque_500(
    client_keeping_server_errors: AsyncClient,
) -> None:
    app.dependency_overrides[get_wallet_service] = BrokenService
    try:
        response = await client_keeping_server_errors.post(f"{API_PREFIX}/wallets")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert "boom" not in response.text


async def test_readiness_reports_503_when_the_database_is_down(client: AsyncClient) -> None:
    app.dependency_overrides[get_session] = BrokenSession
    try:
        response = await client.get("/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


async def test_lifespan_disposes_the_connection_pool() -> None:
    async with lifespan(app):
        pass

    # dispose() swaps in a fresh pool, the engine stays usable afterwards.
    assert engine.pool.checkedout() == 0
