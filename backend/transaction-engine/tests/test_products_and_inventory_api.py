import asyncio
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db_session
from app.main import create_app
from app.models import InventoryMovement, PosTerminal, Product


def _create_sqlite_engine(db_url: str) -> Engine:
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        if db_url != "sqlite+pysqlite:///:memory:":
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


@pytest.fixture()
def api_test_env(
    tmp_path: Path,
) -> Generator[tuple[sessionmaker[Session], httpx.AsyncClient], None, None]:
    db_file = tmp_path / "api_test.db"
    engine = _create_sqlite_engine(f"sqlite+pysqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    app = create_app()

    def override_get_db_session() -> Generator[Session, None, None]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_get_db_session
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    try:
        yield session_factory, client
    finally:
        asyncio.run(client.aclose())
        app.dependency_overrides.clear()
        engine.dispose()


def _create_terminal(
    session_factory: sessionmaker[Session],
    *,
    code: str = "POS-01",
    is_active: bool = True,
) -> PosTerminal:
    with session_factory() as session:
        terminal = PosTerminal(
            terminal_code=code,
            name=f"Register {code}",
            is_active=is_active,
        )
        session.add(terminal)
        session.commit()
        session.refresh(terminal)
        return terminal


async def _create_product_with_stock(
    client: httpx.AsyncClient,
    *,
    sku: str,
    name: str,
    unit_price: str,
    stock: int = 0,
) -> dict:
    create_res = await client.post(
        "/api/v1/products",
        json={"sku": sku, "name": name, "unit_price": unit_price},
    )
    assert create_res.status_code == 201
    product = create_res.json()
    if stock > 0:
        adj_res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": product["id"],
                "delta_quantity": stock,
                "reason": "Opening stock seed",
                "movement_type": "INITIAL_SEED",
            },
        )
        assert adj_res.status_code == 201
        product["stock_quantity"] = adj_res.json()["inventory"]["stock_quantity"]
    return product


def test_create_and_get_product_initializes_zero_stock_and_forbids_direct_stock(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    _session_factory, client = api_test_env

    async def run() -> None:
        # Clients cannot directly set inventory balances on product creation.
        disallowed_res = await client.post(
            "/api/v1/products",
            json={
                "sku": "MILK-1L",
                "name": "Whole Milk 1L",
                "unit_price": "3.50",
                "stock_quantity": 20,
            },
        )
        assert disallowed_res.status_code == 422
        assert disallowed_res.json()["error"]["code"] == "REQUEST_VALIDATION_ERROR"

        create_res = await client.post(
            "/api/v1/products",
            json={
                "sku": "MILK-1L",
                "name": "Whole Milk 1L",
                "unit_price": "3.50",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["sku"] == "MILK-1L"
        assert created["name"] == "Whole Milk 1L"
        assert Decimal(created["unit_price"]) == Decimal("3.50")
        assert created["stock_quantity"] == 0
        assert created["is_active"] is True

        get_res = await client.get(f"/api/v1/products/{created['id']}")
        assert get_res.status_code == 200
        assert get_res.json()["id"] == created["id"]

        movements_res = await client.get(f"/api/v1/inventory/{created['id']}/movements")
        assert movements_res.status_code == 200
        assert movements_res.json()["items"] == []

    asyncio.run(run())


def test_duplicate_sku_rejected(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    _session_factory, client = api_test_env

    async def run() -> None:
        payload = {"sku": "BREAD-01", "name": "Sourdough Loaf", "unit_price": "4.25"}
        res1 = await client.post("/api/v1/products", json=payload)
        assert res1.status_code == 201

        res2 = await client.post("/api/v1/products", json=payload)
        assert res2.status_code == 409
        assert res2.json()["error"]["code"] == "DUPLICATE_RESOURCE"

    asyncio.run(run())


def test_list_products_pagination_and_filters(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    _session_factory, client = api_test_env

    async def run() -> None:
        for idx, active in [(1, True), (2, True), (3, False)]:
            res = await client.post(
                "/api/v1/products",
                json={
                    "sku": f"ITEM-0{idx}",
                    "name": f"Catalog Item {idx}",
                    "unit_price": f"{idx}.99",
                    "is_active": active,
                },
            )
            assert res.status_code == 201

        page1 = await client.get("/api/v1/products?limit=2&offset=0")
        assert page1.status_code == 200
        assert len(page1.json()["items"]) == 2
        assert page1.json()["pagination"] == {"total": 3, "limit": 2, "offset": 0}

        page2 = await client.get("/api/v1/products?limit=2&offset=2")
        assert page2.status_code == 200
        assert len(page2.json()["items"]) == 1

        active_only = await client.get("/api/v1/products?is_active=true&search=Item%202")
        assert active_only.status_code == 200
        assert active_only.json()["pagination"]["total"] == 1
        assert active_only.json()["items"][0]["sku"] == "ITEM-02"

    asyncio.run(run())


def test_update_product_invalid_prices_and_immutable_fields_rejected(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    _session_factory, client = api_test_env

    async def run() -> None:
        # Invalid prices on create.
        for bad_price in ["-1.00", "1.999", "not-a-price"]:
            bad_create = await client.post(
                "/api/v1/products",
                json={"sku": "BAD-PRICE", "name": "Bad Price", "unit_price": bad_price},
            )
            assert bad_create.status_code == 422

        created = (
            await client.post(
                "/api/v1/products",
                json={"sku": "COFFEE-250G", "name": "Espresso Beans", "unit_price": "12.00"},
            )
        ).json()

        patch_res = await client.patch(
            f"/api/v1/products/{created['id']}",
            json={"name": "Dark Roast Espresso", "unit_price": "13.50", "is_active": False},
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["name"] == "Dark Roast Espresso"
        assert Decimal(updated["unit_price"]) == Decimal("13.50")
        assert updated["is_active"] is False

        # Empty update payload rejected.
        bad_patch = await client.patch(f"/api/v1/products/{created['id']}", json={})
        assert bad_patch.status_code == 422

        # Immutable / stock fields rejected on PATCH.
        for immutable_payload in [
            {"sku": "HIJACK-SKU"},
            {"id": str(uuid4())},
            {"stock_quantity": 500},
            {"created_at": "2025-01-01T00:00:00Z"},
        ]:
            immutable_res = await client.patch(
                f"/api/v1/products/{created['id']}",
                json=immutable_payload,
            )
            assert immutable_res.status_code == 422

        # Negative / invalid price on PATCH rejected.
        neg_price = await client.patch(
            f"/api/v1/products/{created['id']}",
            json={"unit_price": "-0.01"},
        )
        assert neg_price.status_code == 422

    asyncio.run(run())


def test_inventory_retrieval_and_stock_additions_reductions(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    session_factory, client = api_test_env
    terminal = _create_terminal(session_factory, code="POS-01")

    async def run() -> None:
        p1 = await _create_product_with_stock(
            client, sku="TEA-BOX", name="Green Tea", unit_price="5.00", stock=10
        )
        p2 = await _create_product_with_stock(
            client, sku="APPLE-KG", name="Red Apples", unit_price="2.50", stock=5
        )

        inv_list = await client.get("/api/v1/inventory?limit=10&offset=0")
        assert inv_list.status_code == 200
        assert inv_list.json()["pagination"]["total"] == 2
        assert [i["sku"] for i in inv_list.json()["items"]] == ["APPLE-KG", "TEA-BOX"]

        filtered_inv = await client.get("/api/v1/inventory?search=TEA")
        assert filtered_inv.status_code == 200
        assert filtered_inv.json()["pagination"]["total"] == 1
        assert filtered_inv.json()["items"][0]["sku"] == "TEA-BOX"

        inv_one = await client.get(f"/api/v1/inventory/{p1['id']}")
        assert inv_one.status_code == 200
        assert inv_one.json()["stock_quantity"] == 10

        add_res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": p1["id"],
                "delta_quantity": 15,
                "reason": "Morning supplier restock",
                "terminal_code": "POS-01",
            },
        )
        assert add_res.status_code == 201
        add_body = add_res.json()
        assert add_body["inventory"]["stock_quantity"] == 25
        assert add_body["inventory"]["version"] == 3
        assert add_body["movement"]["movement_type"] == "RESTOCK"
        assert add_body["movement"]["delta_quantity"] == 15
        assert add_body["movement"]["balance_after"] == 25
        assert add_body["movement"]["reason"] == "Morning supplier restock"
        assert add_body["movement"]["terminal_id"] == str(terminal.id)

        sub_res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": p1["id"],
                "delta_quantity": -25,
                "reason": "Clearance write-off",
            },
        )
        assert sub_res.status_code == 201
        assert sub_res.json()["inventory"]["stock_quantity"] == 0
        assert sub_res.json()["movement"]["movement_type"] == "ADJUSTMENT"
        assert sub_res.json()["movement"]["balance_after"] == 0

        hist_res = await client.get(f"/api/v1/inventory/{p1['id']}/movements?limit=10&offset=0")
        assert hist_res.status_code == 200
        assert hist_res.json()["pagination"]["total"] == 3
        assert [m["delta_quantity"] for m in hist_res.json()["items"]] == [-25, 15, 10]
        assert [m["balance_after"] for m in hist_res.json()["items"]] == [0, 25, 10]

        p2_inv = await client.get(f"/api/v1/inventory/{p2['id']}")
        assert p2_inv.json()["stock_quantity"] == 5

    asyncio.run(run())


def test_negative_stock_prevented_and_missing_reason_rejected(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    _session_factory, client = api_test_env

    async def run() -> None:
        product = await _create_product_with_stock(
            client, sku="JUICE-1L", name="Orange Juice", unit_price="4.00", stock=4
        )

        over_deduct = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": product["id"],
                "delta_quantity": -5,
                "reason": "Attempted excess deduction",
            },
        )
        assert over_deduct.status_code == 409
        assert over_deduct.json()["error"]["code"] == "INSUFFICIENT_STOCK"

        inv = await client.get(f"/api/v1/inventory/{product['id']}")
        assert inv.json()["stock_quantity"] == 4
        movements = await client.get(f"/api/v1/inventory/{product['id']}/movements")
        assert movements.json()["pagination"]["total"] == 1

        zero_delta = await client.post(
            "/api/v1/inventory/adjustments",
            json={"product_id": product["id"], "delta_quantity": 0, "reason": "No-op"},
        )
        assert zero_delta.status_code == 422

        blank_reason = await client.post(
            "/api/v1/inventory/adjustments",
            json={"product_id": product["id"], "delta_quantity": 2, "reason": "   "},
        )
        assert blank_reason.status_code == 422

    asyncio.run(run())


def test_missing_product_missing_inventory_and_inactive_terminal(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
) -> None:
    session_factory, client = api_test_env
    _create_terminal(session_factory, code="POS-99", is_active=False)
    missing_id = str(uuid4())

    # Insert a product row intentionally without an Inventory row to test missing-inventory handling.
    with session_factory() as session:
        orphan_product = Product(
            sku="ORPHAN-01",
            name="Orphan Product",
            unit_price=Decimal("9.99"),
        )
        session.add(orphan_product)
        session.commit()
        orphan_id = str(orphan_product.id)

    async def run() -> None:
        assert (await client.get(f"/api/v1/products/{missing_id}")).status_code == 404
        assert (
            await client.patch(f"/api/v1/products/{missing_id}", json={"name": "Missing"})
        ).status_code == 404
        assert (await client.get(f"/api/v1/inventory/{missing_id}")).status_code == 404
        assert (await client.get(f"/api/v1/inventory/{missing_id}/movements")).status_code == 404
        adj_missing = await client.post(
            "/api/v1/inventory/adjustments",
            json={"product_id": missing_id, "delta_quantity": 5, "reason": "Missing test"},
        )
        assert adj_missing.status_code == 404
        assert adj_missing.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

        # Missing inventory record for an existing product.
        assert (await client.get(f"/api/v1/inventory/{orphan_id}")).status_code == 404
        assert (await client.get(f"/api/v1/inventory/{orphan_id}/movements")).status_code == 404
        adj_orphan = await client.post(
            "/api/v1/inventory/adjustments",
            json={"product_id": orphan_id, "delta_quantity": 5, "reason": "Missing inventory test"},
        )
        assert adj_orphan.status_code == 404
        assert adj_orphan.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

        # Inactive terminal rejection.
        product = await _create_product_with_stock(
            client, sku="SUGAR-1KG", name="Cane Sugar", unit_price="2.00", stock=5
        )
        inactive_res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": product["id"],
                "delta_quantity": 2,
                "reason": "Inactive register attempt",
                "terminal_code": "POS-99",
            },
        )
        assert inactive_res.status_code == 422
        assert inactive_res.json()["error"]["code"] == "VALIDATION_ERROR"

    asyncio.run(run())


def test_transaction_rollback_on_mid_adjustment_failure(
    api_test_env: tuple[sessionmaker[Session], httpx.AsyncClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_factory, client = api_test_env

    async def run() -> None:
        product = await _create_product_with_stock(
            client, sku="ROLLBACK-SKU", name="Rollback Item", unit_price="6.00", stock=10
        )

        original_add = Session.add

        def fail_on_movement_add(self: Session, instance: object, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            if isinstance(instance, InventoryMovement):
                raise SQLAlchemyError("Simulated ledger failure after stock update")
            original_add(self, instance, *args, **kwargs)

        monkeypatch.setattr(Session, "add", fail_on_movement_add)

        res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": product["id"],
                "delta_quantity": -3,
                "reason": "Should roll back completely",
            },
        )
        assert res.status_code == 500
        body = res.json()
        assert body["error"]["code"] == "DATABASE_ERROR"
        assert "Simulated" not in body["error"]["message"]

        monkeypatch.undo()

        inv = (await client.get(f"/api/v1/inventory/{product['id']}")).json()
        assert inv["stock_quantity"] == 10
        assert inv["version"] == 2

        with session_factory() as session:
            movements = (
                session.execute(
                    select(InventoryMovement).where(
                        InventoryMovement.product_id == UUID(product["id"])
                    )
                )
                .scalars()
                .all()
            )
            assert len(movements) == 1
            assert movements[0].movement_type == "INITIAL_SEED"

    asyncio.run(run())


def test_sqlite_concurrent_adjustments_atomic_update_safety(
    tmp_path: Path,
) -> None:
    """Verifies atomic SQL delta updates and non-negative guards under concurrency in SQLite.

    PostgreSQL-specific row locking (SELECT ... FOR UPDATE) requires live PostgreSQL tests
    (see tests/test_postgres_concurrency.py).
    """
    db_file = tmp_path / "concurrent.db"
    engine = _create_sqlite_engine(f"sqlite+pysqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    app = create_app()

    def override_get_db_session() -> Generator[Session, None, None]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_get_db_session

    async def seed_product() -> str:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            product = await _create_product_with_stock(
                client,
                sku="SCARCE-01",
                name="Limited Stock Item",
                unit_price="19.99",
                stock=5,
            )
            return str(product["id"])

    product_id = asyncio.run(seed_product())

    def worker_deduct(worker_index: int) -> int:
        async def call_api() -> int:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                res = await client.post(
                    "/api/v1/inventory/adjustments",
                    json={
                        "product_id": product_id,
                        "delta_quantity": -1,
                        "reason": f"Concurrent deduction #{worker_index}",
                    },
                )
                return res.status_code

        return asyncio.run(call_api())

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(worker_deduct, range(10)))

        assert statuses.count(201) == 5
        assert statuses.count(409) == 5

        async def verify_final_state() -> None:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                inv = (await client.get(f"/api/v1/inventory/{product_id}")).json()
                assert inv["stock_quantity"] == 0
                assert inv["version"] == 7

                movements = (await client.get(f"/api/v1/inventory/{product_id}/movements")).json()
                assert movements["pagination"]["total"] == 6

        asyncio.run(verify_final_state())
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
