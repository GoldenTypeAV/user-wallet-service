"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.wallet import WalletService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_wallet_service(session: SessionDep) -> WalletService:
    """Build a :class:`WalletService` bound to the request session."""
    return WalletService(session)


WalletServiceDep = Annotated[WalletService, Depends(get_wallet_service)]
