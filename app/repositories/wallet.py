"""Data access for wallets and their operation ledger."""

import uuid

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Operation, OperationType, Wallet


class WalletRepository:
    """SQL-level operations on the wallet aggregate."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self) -> Wallet:
        """Insert a new wallet with a zero balance."""
        wallet = Wallet(id=uuid.uuid4(), balance=0)
        self._session.add(wallet)
        await self._session.flush()
        await self._session.refresh(wallet)
        return wallet

    async def get(self, wallet_id: uuid.UUID) -> Wallet | None:
        """Return a wallet or ``None`` if it does not exist."""
        return await self._session.get(Wallet, wallet_id)

    async def apply_delta(self, wallet_id: uuid.UUID, delta: int) -> int | None:
        """Atomically shift the balance by ``delta`` and return the new balance.

        The database computes the new value from the current row, so concurrent
        updates cannot overwrite each other. Under READ COMMITTED a blocked
        writer re-evaluates the WHERE clause once the row lock is released,
        which is what makes the ``balance + delta >= 0`` guard reliable.

        Returns ``None`` if nothing was updated: the wallet is missing or the
        guard rejected the change. The caller tells the two apart.
        """
        stmt = (
            update(Wallet)
            .where(Wallet.id == wallet_id, Wallet.balance + delta >= 0)
            .values(balance=Wallet.balance + delta, updated_at=func.now())
            .returning(Wallet.balance)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def add_operation(
        self,
        wallet_id: uuid.UUID,
        operation_type: OperationType,
        amount: int,
        balance_after: int,
    ) -> Operation:
        """Append a ledger entry for a balance change."""
        operation = Operation(
            id=uuid.uuid4(),
            wallet_id=wallet_id,
            operation_type=operation_type,
            amount=amount,
            balance_after=balance_after,
        )
        self._session.add(operation)
        await self._session.flush()
        await self._session.refresh(operation)
        return operation
