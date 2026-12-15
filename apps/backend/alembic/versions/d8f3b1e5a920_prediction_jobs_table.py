"""prediction_jobs table for durable Digital Twin predictions

Revision ID: d8f3b1e5a920
Revises: c9e4a7f21d58
Create Date: 2026-12-08 09:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.services.rls import disable_rls_sql, harden_public_tables_sql

revision: str = "d8f3b1e5a920"
down_revision: Union[str, Sequence[str], None] = "c9e4a7f21d58"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

HARDENED_PUBLIC_TABLES: tuple[str, ...] = ("prediction_jobs",)


def upgrade() -> None:
    """Create durable prediction_jobs table with PostgreSQL RLS hardening."""
    bind = op.get_bind()

    op.create_table(
        "prediction_jobs",
        sa.Column("job_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("detected_gender", sa.String(length=20), server_default="uncertain", nullable=False),
        sa.Column("gender_mismatch_warning", sa.Text(), nullable=True),
        sa.Column("progress_current", sa.Integer(), server_default="0", nullable=False),
        sa.Column("progress_total", sa.Integer(), server_default="3", nullable=False),
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("stage_message", sa.String(length=255), server_default="", nullable=False),
        sa.Column("completed_days", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("error_is_safety_filter", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("cached", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')",
            name="ck_prediction_jobs_status",
        ),
        sa.CheckConstraint(
            "detected_gender IN ('male', 'female', 'uncertain')",
            name="ck_prediction_jobs_detected_gender",
        ),
        sa.CheckConstraint(
            "progress_current >= 0 AND progress_total >= 1 AND progress_percent >= 0 AND progress_percent <= 100",
            name="ck_prediction_jobs_progress_bounds",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_id"),
    )
    op.create_index("ix_prediction_jobs_user_created", "prediction_jobs", ["user_id", "created_at"], unique=False)
    op.create_index("ix_prediction_jobs_user_cache", "prediction_jobs", ["user_id", "cache_key"], unique=False)

    if bind.dialect.name == "postgresql":
        for statement in harden_public_tables_sql(HARDENED_PUBLIC_TABLES, include_revokes=True):
            op.execute(statement)


def downgrade() -> None:
    """Drop prediction_jobs table."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for statement in disable_rls_sql(HARDENED_PUBLIC_TABLES):
            op.execute(statement)
    op.drop_index("ix_prediction_jobs_user_cache", table_name="prediction_jobs")
    op.drop_index("ix_prediction_jobs_user_created", table_name="prediction_jobs")
    op.drop_table("prediction_jobs")
