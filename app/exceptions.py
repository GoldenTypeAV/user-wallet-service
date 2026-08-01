"""Domain exceptions, each carrying its HTTP status and a stable ``code``."""

from typing import Any
from uuid import UUID


class AppError(Exception):
    """Base class for expected, client-visible failures."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    message: str = "Internal server error."

    def __init__(
        self,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details or {}
        super().__init__(self.message)


class WalletNotFoundError(AppError):
    """Requested wallet does not exist."""

    status_code = 404
    code = "WALLET_NOT_FOUND"

    def __init__(self, wallet_id: UUID) -> None:
        super().__init__(
            message=f"Wallet {wallet_id} not found.",
            details={"wallet_id": str(wallet_id)},
        )


class InsufficientFundsError(AppError):
    """Withdrawal rejected because it would drive the balance below zero."""

    status_code = 409
    code = "INSUFFICIENT_FUNDS"

    def __init__(self, wallet_id: UUID, balance: int, requested: int) -> None:
        super().__init__(
            message="Insufficient funds for the requested withdrawal.",
            details={
                "wallet_id": str(wallet_id),
                "balance": balance,
                "requested": requested,
            },
        )


class ValidationError(AppError):
    """Request payload or path parameters failed validation."""

    status_code = 422
    code = "VALIDATION_ERROR"
    message = "Request validation failed."
