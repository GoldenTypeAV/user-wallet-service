"""Request and response models for the wallet API."""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import MAX_OPERATION_AMOUNT, MIN_OPERATION_AMOUNT
from app.models import Operation, OperationType, Wallet

Amount = Annotated[
    int,
    Field(
        strict=True,
        ge=MIN_OPERATION_AMOUNT,
        le=MAX_OPERATION_AMOUNT,
        description="Amount in minor currency units. Strictly positive integer.",
        examples=[1000],
    ),
]


class OperationRequest(BaseModel):
    """Body of ``POST /wallets/{wallet_id}/operation``."""

    model_config = ConfigDict(extra="forbid")

    operation_type: OperationType = Field(description="DEPOSIT or WITHDRAW.")
    amount: Amount


class WalletResponse(BaseModel):
    """Current state of a wallet."""

    wallet_id: UUID
    balance: int = Field(description="Current balance in minor currency units.")
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, wallet: Wallet) -> Self:
        return cls(
            wallet_id=wallet.id,
            balance=wallet.balance,
            created_at=wallet.created_at,
            updated_at=wallet.updated_at,
        )


class OperationResponse(BaseModel):
    """Result of an applied balance operation."""

    operation_id: UUID
    wallet_id: UUID
    operation_type: OperationType
    amount: int
    balance: int = Field(description="Wallet balance after the operation.")
    created_at: datetime

    @classmethod
    def from_model(cls, operation: Operation) -> Self:
        return cls(
            operation_id=operation.id,
            wallet_id=operation.wallet_id,
            operation_type=operation.operation_type,
            amount=operation.amount,
            balance=operation.balance_after,
            created_at=operation.created_at,
        )


class ErrorDetail(BaseModel):
    """Machine-readable error description."""

    code: str = Field(examples=["WALLET_NOT_FOUND"])
    message: str
    details: dict[str, object] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Uniform error envelope used by every failing endpoint."""

    error: ErrorDetail
