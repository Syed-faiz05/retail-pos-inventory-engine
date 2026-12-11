from collections.abc import Generator
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.models import (
    IdempotencyKey,
    Inventory,
    InventoryMovement,
    Order,
    OrderItem,
    PosTerminal,
    Product,
)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Isolated SQLite database with foreign keys enabled to verify ORM constraints and relations."""
    engine: Engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    testing_session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    session = testing_session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _seed_terminal_and_product(session: Session, stock: int = 10) -> tuple[PosTerminal, Product]:
    terminal = PosTerminal(terminal_code="POS-01", name="Front Register 1")
    product = Product(sku="MILK-1L", name="Whole Milk 1L", unit_price=Decimal("3.50"))
    product.inventory = Inventory(stock_quantity=stock)
    session.add_all([terminal, product])
    session.commit()
    return terminal, product


def test_relationships_and_ledger_creation(db_session: Session) -> None:
    terminal, product = _seed_terminal_and_product(db_session, stock=20)

    order = Order(
        terminal_id=terminal.id,
        idempotency_key="idem-001",
        status="COMPLETED",
        total_amount=Decimal("7.00"),
    )
    order_item = OrderItem(
        order=order,
        product_id=product.id,
        quantity=2,
        unit_price=Decimal("3.50"),
        line_total=Decimal("7.00"),
    )
    product.inventory.stock_quantity = 18
    movement = InventoryMovement(
        product_id=product.id,
        order=order,
        terminal_id=terminal.id,
        movement_type="SALE",
        delta_quantity=-2,
        balance_after=18,
    )
    idem = IdempotencyKey(
        terminal_id=terminal.id,
        idempotency_key="idem-001",
        request_hash="a" * 64,
        status="COMPLETED",
        response_status_code=201,
        response_body={"order_id": str(order.id)},
    )
    db_session.add_all([order, order_item, movement, idem])
    db_session.commit()

    fetched_order = db_session.execute(select(Order)).scalar_one()
    assert fetched_order.terminal.terminal_code == "POS-01"
    assert len(fetched_order.items) == 1
    assert fetched_order.items[0].product.sku == "MILK-1L"
    assert product.inventory.stock_quantity == 18


def test_negative_stock_and_negative_price_rejected(db_session: Session) -> None:
    _terminal, product = _seed_terminal_and_product(db_session, stock=5)

    product.inventory.stock_quantity = -1
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_product = Product(sku="BAD-PRICE", name="Invalid", unit_price=Decimal("-0.01"))
    db_session.add(bad_product)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_zero_quantity_and_zero_movement_delta_rejected(db_session: Session) -> None:
    terminal, product = _seed_terminal_and_product(db_session, stock=5)
    order = Order(
        terminal_id=terminal.id,
        idempotency_key="idem-qty",
        status="COMPLETED",
        total_amount=Decimal("0.00"),
    )
    db_session.add(order)
    db_session.flush()

    db_session.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            quantity=0,
            unit_price=Decimal("3.50"),
            line_total=Decimal("0.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        InventoryMovement(
            product_id=product.id,
            movement_type="ADJUSTMENT",
            delta_quantity=0,
            balance_after=5,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraints_prevent_duplicates(db_session: Session) -> None:
    terminal, product = _seed_terminal_and_product(db_session, stock=10)

    db_session.add(Product(sku="MILK-1L", name="Duplicate SKU", unit_price=Decimal("1.00")))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(PosTerminal(terminal_code="POS-01", name="Duplicate Terminal"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(Inventory(product_id=product.id, stock_quantity=5))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        Order(
            terminal_id=terminal.id,
            idempotency_key="dup-key",
            status="COMPLETED",
            total_amount=Decimal("3.50"),
        )
    )
    db_session.commit()

    db_session.add(
        Order(
            terminal_id=terminal.id,
            idempotency_key="dup-key",
            status="COMPLETED",
            total_amount=Decimal("3.50"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        IdempotencyKey(
            terminal_id=terminal.id,
            idempotency_key="dup-idem",
            request_hash="b" * 64,
        )
    )
    db_session.commit()

    db_session.add(
        IdempotencyKey(
            terminal_id=terminal.id,
            idempotency_key="dup-idem",
            request_hash="b" * 64,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_foreign_key_restrict_and_order_item_cascade(db_session: Session) -> None:
    terminal, product = _seed_terminal_and_product(db_session, stock=10)

    # Deleting a product referenced by inventory must fail (ON DELETE RESTRICT).
    db_session.delete(product)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting an order cascades to its order_items.
    order = Order(
        terminal_id=terminal.id,
        idempotency_key="cascade-test",
        status="COMPLETED",
        total_amount=Decimal("3.50"),
    )
    item = OrderItem(
        order=order,
        product_id=product.id,
        quantity=1,
        unit_price=Decimal("3.50"),
        line_total=Decimal("3.50"),
    )
    db_session.add_all([order, item])
    db_session.commit()

    db_session.delete(order)
    db_session.commit()
    assert db_session.execute(select(OrderItem)).scalars().all() == []


def test_atomic_rollback_preserves_inventory(db_session: Session) -> None:
    terminal, product = _seed_terminal_and_product(db_session, stock=5)

    product.inventory.stock_quantity = 3
    db_session.add(
        Order(
            terminal_id=terminal.id,
            idempotency_key="rollback-test",
            status="INVALID_STATUS",  # Violates CHECK constraint mid-transaction
            total_amount=Decimal("7.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    refreshed = db_session.execute(
        select(Inventory).where(Inventory.product_id == product.id)
    ).scalar_one()
    assert refreshed.stock_quantity == 5
