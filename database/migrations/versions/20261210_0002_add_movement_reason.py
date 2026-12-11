"""add reason column to inventory_movements

Revision ID: 0002_add_movement_reason
Revises: 0001_initial_schema
Create Date: 2026-12-10 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_add_movement_reason"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "inventory_movements",
        sa.Column("reason", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("inventory_movements", "reason")
