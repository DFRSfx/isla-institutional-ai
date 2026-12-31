"""add message feedback columns

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "c3d4e5f6a7b8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("feedback_rating", sa.String(length=8), nullable=True))
    op.add_column("messages", sa.Column("feedback_reason", sa.Text(), nullable=True))
    op.add_column(
        "messages",
        sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "feedback_at")
    op.drop_column("messages", "feedback_reason")
    op.drop_column("messages", "feedback_rating")
