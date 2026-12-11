"""add index on orders.created_at for global order listing

Revision ID: 0003_add_orders_created_at_index
Revises: 0002_add_movement_reason
Create Date: 2026-12-10 23:45:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_add_orders_created_at_index"
down_revision: Union[str, Sequence[str], None] = "0002_add_movement_reason"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_orders_created_at", "orders", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_orders_created_at", table_name="orders")
