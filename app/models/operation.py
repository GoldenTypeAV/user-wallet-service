"""Operation ledger table."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OperationType(enum.StrEnum):
    """Kind of balance change requested by the client."""

    DEPOSIT = "DEPOSIT"
    WITHDRAW = "WITHDRAW"

    @property
    def sign(self) -> int:
        """Return ``+1`` for deposits and ``-1`` for withdrawals."""
        return 1 if self is OperationType.DEPOSIT else -1


class Operation(Base):
    """Append-only ledger entry, written in the same transaction as the balance change."""

    __tablename__ = "operations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("balance_after >= 0", name="balance_after_non_negative"),
        Index("ix_operations_wallet_id_created_at", "wallet_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("wallets.id", ondelete="CASCADE"),
        nullable=False,
    )
    operation_type: Mapped[OperationType] = mapped_column(
        Enum(OperationType, name="operation_type", native_enum=True),
        nullable=False,
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"<Operation id={self.id} wallet_id={self.wallet_id} "
            f"type={self.operation_type.value} amount={self.amount}>"
        )
