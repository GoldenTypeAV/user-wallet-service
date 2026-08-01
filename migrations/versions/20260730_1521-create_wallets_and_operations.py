"""create wallets and operations

Revision ID: a96086920b98
Revises:
Create Date: 2026-07-30 15:21:49.018896

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a96086920b98"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Declared explicitly so that downgrade drops the type: autogenerate creates it
# implicitly but never removes it, which breaks a downgrade/upgrade cycle.
operation_type = postgresql.ENUM(
    "DEPOSIT",
    "WITHDRAW",
    name="operation_type",
    create_type=False,
)


def upgrade() -> None:
    operation_type.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "wallets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("balance", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("balance >= 0", name=op.f("ck_wallets_balance_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wallets")),
    )

    op.create_table(
        "operations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("wallet_id", sa.UUID(), nullable=False),
        sa.Column("operation_type", operation_type, nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("balance_after", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_operations_amount_positive")),
        sa.CheckConstraint(
            "balance_after >= 0",
            name=op.f("ck_operations_balance_after_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["wallet_id"],
            ["wallets.id"],
            name=op.f("fk_operations_wallet_id_wallets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operations")),
    )
    # For reading a wallet's ledger ordered by time.
    op.create_index(
        "ix_operations_wallet_id_created_at",
        "operations",
        ["wallet_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_operations_wallet_id_created_at", table_name="operations")
    op.drop_table("operations")
    op.drop_table("wallets")
    operation_type.drop(op.get_bind(), checkfirst=True)
