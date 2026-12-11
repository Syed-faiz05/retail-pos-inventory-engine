from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.database import Base
from app.models import Inventory


EXPECTED_TABLES = {
    "products",
    "inventory",
    "pos_terminals",
    "orders",
    "order_items",
    "idempotency_keys",
    "inventory_movements",
}


def test_all_domain_tables_registered_on_base_metadata() -> None:
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))


def test_postgresql_ddl_types_and_constraints() -> None:
    dialect = postgresql.dialect()
    ddl_by_table = {
        table_name: str(CreateTable(table).compile(dialect=dialect))
        for table_name, table in Base.metadata.tables.items()
    }

    assert "NUMERIC(12, 2)" in ddl_by_table["products"]
    assert "ck_products_unit_price_non_negative" in ddl_by_table["products"]
    assert "UUID" in ddl_by_table["products"]

    assert "ck_inventory_stock_quantity_non_negative" in ddl_by_table["inventory"]
    assert "uq_inventory_product_id" in ddl_by_table["inventory"]

    assert "uq_orders_terminal_idempotency_key" in ddl_by_table["orders"]
    assert "NUMERIC(12, 2)" in ddl_by_table["orders"]

    assert "uq_order_items_order_product" in ddl_by_table["order_items"]
    assert "ck_order_items_quantity_positive" in ddl_by_table["order_items"]

    assert "JSONB" in ddl_by_table["idempotency_keys"]
    assert "uq_idempotency_keys_terminal_key" in ddl_by_table["idempotency_keys"]

    assert "ck_inventory_movements_balance_after_non_negative" in ddl_by_table["inventory_movements"]
    assert "ck_inventory_movements_delta_quantity_non_zero" in ddl_by_table["inventory_movements"]


def test_database_url_secret_is_masked_in_settings() -> None:
    settings = Settings(
        DATABASE_URL=SecretStr("postgresql+psycopg://user:super_secret_pw@localhost:5432/retail_pos")
    )
    assert "super_secret_pw" not in str(settings.database_url)
    assert "super_secret_pw" not in repr(settings)


def test_alembic_script_directory_has_single_linear_head() -> None:
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    script_dir = ScriptDirectory.from_config(alembic_cfg)

    heads = script_dir.get_heads()
    assert heads == ["0003_add_orders_created_at_index"]

    revisions = [rev.revision for rev in script_dir.walk_revisions()]
    assert revisions == [
        "0003_add_orders_created_at_index",
        "0002_add_movement_reason",
        "0001_initial_schema",
    ]


def test_inventory_row_lock_compiles_for_update_on_postgresql() -> None:
    stmt = (
        select(Inventory)
        .where(Inventory.product_id == uuid4())
        .with_for_update()
    )
    compiled = str(stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in compiled
