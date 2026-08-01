"""Wallet endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, status

from app.api.deps import WalletServiceDep
from app.schemas.wallet import (
    ErrorResponse,
    OperationRequest,
    OperationResponse,
    WalletResponse,
)

router = APIRouter(prefix="/wallets", tags=["wallets"])

WalletIdPath = Annotated[UUID, Path(description="Wallet UUID.")]

NOT_FOUND_RESPONSE: dict[int | str, dict[str, object]] = {
    status.HTTP_404_NOT_FOUND: {
        "model": ErrorResponse,
        "description": "Wallet does not exist.",
    },
}


@router.post(
    "",
    response_model=WalletResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a wallet",
    description="Creates a wallet with a zero balance and returns its generated UUID.",
)
async def create_wallet(service: WalletServiceDep) -> WalletResponse:
    wallet = await service.create_wallet()
    return WalletResponse.from_model(wallet)


@router.get(
    "/{wallet_id}",
    response_model=WalletResponse,
    responses=NOT_FOUND_RESPONSE,
    summary="Get the current balance of a wallet",
)
async def get_wallet(wallet_id: WalletIdPath, service: WalletServiceDep) -> WalletResponse:
    wallet = await service.get_wallet(wallet_id)
    return WalletResponse.from_model(wallet)


@router.post(
    "/{wallet_id}/operation",
    response_model=OperationResponse,
    status_code=status.HTTP_200_OK,
    responses={
        **NOT_FOUND_RESPONSE,
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Withdrawal exceeds the available balance.",
        },
    },
    summary="Deposit to or withdraw from a wallet",
    description=(
        "Applies an atomic balance change. Concurrent operations on the same wallet "
        "are serialised by the database."
    ),
)
async def create_operation(
    wallet_id: WalletIdPath,
    payload: OperationRequest,
    service: WalletServiceDep,
) -> OperationResponse:
    operation = await service.apply_operation(
        wallet_id=wallet_id,
        operation_type=payload.operation_type,
        amount=payload.amount,
    )
    return OperationResponse.from_model(operation)
