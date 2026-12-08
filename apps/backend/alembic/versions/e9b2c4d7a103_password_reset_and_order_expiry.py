"""password_reset_tokens table and orders.expires_at column

Revision ID: e9b2c4d7a103
Revises: d8f3b1e5a920
Create Date: 2026-12-08 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.services.rls import disable_rls_sql, harden_public_tables_sql

revision: str = "e9b2c4d7a103"
down_revision: Union[str, Sequence[str], None] = "d8f3b1e5a920"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

HARDENED_PUBLIC_TABLES: tuple[str, ...] = ("password_reset_tokens",)


def upgrade() -> None:
    """Create password_reset_tokens table (with RLS) and add orders.expires_at."""
    bind = op.get_bind()

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"], unique=False)
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)
    op.create_index(
        "ix_password_reset_tokens_user_expires",
        "password_reset_tokens",
        ["user_id", "expires_at"],
        unique=False,
    )

    op.add_column("orders", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_orders_expires_at", "orders", ["expires_at"], unique=False)

    if bind.dialect.name == "postgresql":
        for statement in harden_public_tables_sql(HARDENED_PUBLIC_TABLES, include_revokes=False):
            op.execute(statement)


def downgrade() -> None:
    """Drop orders.expires_at and password_reset_tokens."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for statement in disable_rls_sql(HARDENED_PUBLIC_TABLES):
            op.execute(statement)

    op.drop_index("ix_orders_expires_at", table_name="orders")
    op.drop_column("orders", "expires_at")
    op.drop_index("ix_password_reset_tokens_user_expires", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_token_hash", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
