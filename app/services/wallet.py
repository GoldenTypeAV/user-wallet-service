"""Wallet business logic and transaction boundaries."""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import InsufficientFundsError, WalletNotFoundError
from app.models import Operation, OperationType, Wallet
from app.repositories.wallet import WalletRepository

logger = logging.getLogger(__name__)


class WalletService:
    """Use cases for the wallet aggregate, and the transaction boundary."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = WalletRepository(session)

    async def create_wallet(self) -> Wallet:
        """Create an empty wallet."""
        wallet = await self._repo.create()
        await self._session.commit()
        logger.info("wallet %s created", wallet.id)
        return wallet

    async def get_wallet(self, wallet_id: uuid.UUID) -> Wallet:
        """Return a wallet or raise :class:`WalletNotFoundError`."""
        wallet = await self._repo.get(wallet_id)
        if wallet is None:
            raise WalletNotFoundError(wallet_id)
        return wallet

    async def apply_operation(
        self,
        wallet_id: uuid.UUID,
        operation_type: OperationType,
        amount: int,
    ) -> Operation:
        """Apply a deposit or withdrawal, committing it together with its ledger entry."""
        delta = operation_type.sign * amount

        new_balance = await self._repo.apply_delta(wallet_id, delta)
        if new_balance is None:
            # Nothing updated: the wallet is missing, or the guard rejected it.
            wallet = await self._repo.get(wallet_id)
            if wallet is None:
                raise WalletNotFoundError(wallet_id)
            raise InsufficientFundsError(
                wallet_id=wallet_id,
                balance=wallet.balance,
                requested=amount,
            )

        operation = await self._repo.add_operation(
            wallet_id=wallet_id,
            operation_type=operation_type,
            amount=amount,
            balance_after=new_balance,
        )
        await self._session.commit()
        logger.info(
            "wallet %s: %s %d, balance %d",
            wallet_id,
            operation_type.value,
            amount,
            new_balance,
        )
        return operation
