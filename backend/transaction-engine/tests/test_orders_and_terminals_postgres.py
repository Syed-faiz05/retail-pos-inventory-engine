import asyncio
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import os
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv
import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db_session
from app.main import create_app
from app.models import IdempotencyKey, Inventory, InventoryMovement, Order


_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
if _ROOT_ENV.exists():
    load_dotenv(_ROOT_ENV, override=False)


def _require_postgres_url() -> str:
    url = os.getenv("POSTGRES_TEST_URL")
    if not url:
        pytest.skip("POSTGRES_TEST_URL is not set; PostgreSQL integration tests skipped.")
    return url


@pytest.fixture()
def pg_env() -> Generator[tuple[sessionmaker[Session], httpx.AsyncClient, str], None, None]:
    """Provides a live PostgreSQL session factory, AsyncClient, and unique run prefix."""
    pg_url = _require_postgres_url()
    engine = create_engine(pg_url, pool_size=20, max_overflow=15, future=True)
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
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )
    prefix = uuid4().hex[:8].upper()

    try:
        yield session_factory, client, prefix
    finally:
        asyncio.run(client.aclose())
        app.dependency_overrides.clear()
        engine.dispose()


async def _register_terminal(
    client: httpx.AsyncClient,
    *,
    code: str,
    name: str,
    is_active: bool = True,
) -> dict:
    res = await client.post(
        "/api/v1/terminals",
        json={"terminal_code": code, "name": name, "is_active": is_active},
    )
    assert res.status_code == 201
    return res.json()


async def _create_stocked_product(
    client: httpx.AsyncClient,
    *,
    sku: str,
    name: str,
    unit_price: str,
    stock: int,
    is_active: bool = True,
) -> dict:
    prod_res = await client.post(
        "/api/v1/products",
        json={
            "sku": sku,
            "name": name,
            "unit_price": unit_price,
            "is_active": is_active,
        },
    )
    assert prod_res.status_code == 201
    product = prod_res.json()
    if stock > 0:
        adj_res = await client.post(
            "/api/v1/inventory/adjustments",
            json={
                "product_id": product["id"],
                "delta_quantity": stock,
                "reason": "Seed stock for PostgreSQL order test",
                "movement_type": "INITIAL_SEED",
            },
        )
        assert adj_res.status_code == 201
        product["stock_quantity"] = adj_res.json()["inventory"]["stock_quantity"]
    return product


@pytest.mark.postgres
def test_terminals_registration_duplicate_and_pagination(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    _session_factory, client, prefix = pg_env

    async def run() -> None:
        t1 = await _register_terminal(client, code=f"{prefix}-T01", name="Register 1")
        t2 = await _register_terminal(client, code=f"{prefix}-T02", name="Register 2", is_active=False)
        assert t1["is_active"] is True
        assert t2["is_active"] is False

        dup = await client.post(
            "/api/v1/terminals",
            json={"terminal_code": f"{prefix}-T01", "name": "Duplicate"},
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "DUPLICATE_RESOURCE"

        listed = await client.get("/api/v1/terminals?limit=100&offset=0")
        assert listed.status_code == 200
        codes = {item["terminal_code"] for item in listed.json()["items"]}
        assert f"{prefix}-T01" in codes
        assert f"{prefix}-T02" in codes

    asyncio.run(run())


@pytest.mark.postgres
def test_single_and_multi_product_checkout_totals_and_movements(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    session_factory, client, prefix = pg_env

    async def run() -> None:
        terminal = await _register_terminal(client, code=f"{prefix}-POS1", name="POS 1")
        p1 = await _create_stocked_product(
            client, sku=f"{prefix}-P1", name="Item One", unit_price="3.33", stock=10
        )
        p2 = await _create_stocked_product(
            client, sku=f"{prefix}-P2", name="Item Two", unit_price="1.49", stock=8
        )

        # Single-product checkout
        single_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-single-1"},
            json={
                "terminal_id": terminal["id"],
                "items": [{"product_id": p1["id"], "quantity": 2}],
            },
        )
        assert single_res.status_code == 201
        single = single_res.json()
        assert Decimal(single["subtotal_amount"]) == Decimal("6.66")
        assert Decimal(single["total_amount"]) == Decimal("6.66")
        assert len(single["items"]) == 1

        # Multi-product checkout (3.33 * 3 + 1.49 * 2 = 9.99 + 2.98 = 12.97)
        multi_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-multi-1"},
            json={
                "terminal_code": terminal["terminal_code"],
                "items": [
                    {"product_id": p1["id"], "quantity": 3},
                    {"product_id": p2["id"], "quantity": 2},
                ],
            },
        )
        assert multi_res.status_code == 201
        multi = multi_res.json()
        assert Decimal(multi["subtotal_amount"]) == Decimal("12.97")
        assert Decimal(multi["total_amount"]) == Decimal("12.97")
        assert len(multi["items"]) == 2

        inv1 = (await client.get(f"/api/v1/inventory/{p1['id']}")).json()
        inv2 = (await client.get(f"/api/v1/inventory/{p2['id']}")).json()
        assert inv1["stock_quantity"] == 5
        assert inv1["version"] == 4
        assert inv2["stock_quantity"] == 6
        assert inv2["version"] == 3

        with session_factory() as session:
            movements = (
                session.execute(
                    select(InventoryMovement).where(
                        InventoryMovement.order_id == UUID(multi["id"])
                    )
                )
                .scalars()
                .all()
            )
            assert len(movements) == 2
            by_pid = {str(m.product_id): m for m in movements}
            assert by_pid[p1["id"]].movement_type == "SALE"
            assert by_pid[p1["id"]].delta_quantity == -3
            assert by_pid[p1["id"]].balance_after == 5
            assert by_pid[p2["id"]].delta_quantity == -2
            assert by_pid[p2["id"]].balance_after == 6

    asyncio.run(run())


@pytest.mark.postgres
def test_server_authoritative_pricing_ignores_client_prices(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    _session_factory, client, prefix = pg_env

    async def run() -> None:
        terminal = await _register_terminal(client, code=f"{prefix}-POS1", name="POS 1")
        product = await _create_stocked_product(
            client, sku=f"{prefix}-TV", name="Monitor", unit_price="199.99", stock=5
        )

        res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-price-check"},
            json={
                "terminal_id": terminal["id"],
                "total_amount": "0.02",
                "items": [
                    {
                        "product_id": product["id"],
                        "quantity": 2,
                        "unit_price": "0.01",
                        "line_total": "0.02",
                    }
                ],
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert Decimal(body["total_amount"]) == Decimal("399.98")
        assert Decimal(body["items"][0]["unit_price"]) == Decimal("199.99")

        # Updating catalog price afterward does not alter the historical order snapshot.
        patch_res = await client.patch(
            f"/api/v1/products/{product['id']}",
            json={"unit_price": "249.99"},
        )
        assert patch_res.status_code == 200
        fetched = (await client.get(f"/api/v1/orders/{body['id']}")).json()
        assert Decimal(fetched["total_amount"]) == Decimal("399.98")

    asyncio.run(run())


@pytest.mark.postgres
def test_order_validation_and_failure_cases(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    _session_factory, client, prefix = pg_env

    async def run() -> None:
        active_term = await _register_terminal(client, code=f"{prefix}-ACT", name="Active")
        inactive_term = await _register_terminal(
            client, code=f"{prefix}-INA", name="Inactive", is_active=False
        )
        active_prod = await _create_stocked_product(
            client, sku=f"{prefix}-OK", name="Active Item", unit_price="5.00", stock=3
        )
        short_prod = await _create_stocked_product(
            client, sku=f"{prefix}-LOW", name="Scarce Item", unit_price="8.00", stock=1
        )
        inactive_prod = await _create_stocked_product(
            client,
            sku=f"{prefix}-OFF",
            name="Inactive Item",
            unit_price="4.00",
            stock=5,
            is_active=False,
        )

        # Empty order rejected
        empty_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-empty"},
            json={"terminal_id": active_term["id"], "items": []},
        )
        assert empty_res.status_code == 422

        # Invalid quantity rejected
        for bad_qty in [0, -3]:
            qty_res = await client.post(
                "/api/v1/orders",
                headers={"Idempotency-Key": f"{prefix}-qty-{bad_qty}"},
                json={
                    "terminal_id": active_term["id"],
                    "items": [{"product_id": active_prod["id"], "quantity": bad_qty}],
                },
            )
            assert qty_res.status_code == 422

        # Duplicate product entries rejected
        dup_prod_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-dup-prod"},
            json={
                "terminal_id": active_term["id"],
                "items": [
                    {"product_id": active_prod["id"], "quantity": 1},
                    {"product_id": active_prod["id"], "quantity": 2},
                ],
            },
        )
        assert dup_prod_res.status_code == 422

        # Unknown terminal rejected
        unknown_term = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-unknown-term"},
            json={
                "terminal_id": str(uuid4()),
                "items": [{"product_id": active_prod["id"], "quantity": 1}],
            },
        )
        assert unknown_term.status_code == 404

        # Inactive terminal rejected
        inact_term_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-inact-term"},
            json={
                "terminal_id": inactive_term["id"],
                "items": [{"product_id": active_prod["id"], "quantity": 1}],
            },
        )
        assert inact_term_res.status_code == 422

        # Inactive product rejected
        inact_prod_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-inact-prod"},
            json={
                "terminal_id": active_term["id"],
                "items": [{"product_id": inactive_prod["id"], "quantity": 1}],
            },
        )
        assert inact_prod_res.status_code == 422

        # Insufficient stock on second item rolls back entire multi-item order
        insuff_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": f"{prefix}-insuff"},
            json={
                "terminal_id": active_term["id"],
                "items": [
                    {"product_id": active_prod["id"], "quantity": 2},
                    {"product_id": short_prod["id"], "quantity": 2},
                ],
            },
        )
        assert insuff_res.status_code == 409
        assert insuff_res.json()["error"]["code"] == "INSUFFICIENT_STOCK"

        # Active item stock must remain completely untouched at 3
        inv_ok = (await client.get(f"/api/v1/inventory/{active_prod['id']}")).json()
        assert inv_ok["stock_quantity"] == 3

    asyncio.run(run())


@pytest.mark.postgres
def test_idempotency_replay_and_payload_mismatch(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    session_factory, client, prefix = pg_env

    async def run() -> None:
        t1 = await _register_terminal(client, code=f"{prefix}-T1", name="T1")
        t2 = await _register_terminal(client, code=f"{prefix}-T2", name="T2")
        p1 = await _create_stocked_product(
            client, sku=f"{prefix}-IDEM1", name="Bread", unit_price="2.50", stock=10
        )

        key = f"{prefix}-same-key"
        payload = {
            "terminal_id": t1["id"],
            "items": [{"product_id": p1["id"], "quantity": 3}],
        }
        first = await client.post("/api/v1/orders", headers={"Idempotency-Key": key}, json=payload)
        assert first.status_code == 201
        assert first.headers.get("x-idempotent-replay") is None

        # Same terminal + same key + same payload -> exact original order, no extra deduction
        replay = await client.post("/api/v1/orders", headers={"Idempotency-Key": key}, json=payload)
        assert replay.status_code == 201
        assert replay.headers.get("x-idempotent-replay") == "true"
        assert replay.json() == first.json()

        inv = (await client.get(f"/api/v1/inventory/{p1['id']}")).json()
        assert inv["stock_quantity"] == 7

        # Same terminal + same key + different payload -> 409 IDEMPOTENCY_CONFLICT
        mismatch = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": key},
            json={
                "terminal_id": t1["id"],
                "items": [{"product_id": p1["id"], "quantity": 4}],
            },
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

        # Different terminal using same key string is scoped per terminal and succeeds cleanly
        other_term_res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": key},
            json={
                "terminal_id": t2["id"],
                "items": [{"product_id": p1["id"], "quantity": 2}],
            },
        )
        assert other_term_res.status_code == 201
        assert other_term_res.json()["id"] != first.json()["id"]

        with session_factory() as session:
            orders_for_t1 = (
                session.execute(select(Order).where(Order.terminal_id == UUID(t1["id"])))
                .scalars()
                .all()
            )
            assert len(orders_for_t1) == 1

    asyncio.run(run())


@pytest.mark.postgres
def test_rollback_leaves_no_stuck_in_progress_idempotency_row(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_factory, client, prefix = pg_env

    async def run() -> None:
        terminal = await _register_terminal(client, code=f"{prefix}-RB", name="Rollback POS")
        product = await _create_stocked_product(
            client, sku=f"{prefix}-RB-SKU", name="Rollback Product", unit_price="10.00", stock=5
        )
        idem_key = f"{prefix}-rollback-key"

        original_add_all = Session.add_all

        def fail_on_order_item(self: Session, instances: object, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise SQLAlchemyError("Simulated mid-checkout failure")

        monkeypatch.setattr(Session, "add_all", fail_on_order_item)

        failed = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": idem_key},
            json={
                "terminal_id": terminal["id"],
                "items": [{"product_id": product["id"], "quantity": 2}],
            },
        )
        assert failed.status_code == 500
        assert failed.json()["error"]["code"] == "DATABASE_ERROR"

        monkeypatch.setattr(Session, "add_all", original_add_all)

        # Verify zero stuck IN_PROGRESS idempotency rows and zero stock deduction
        with session_factory() as session:
            idem_rows = (
                session.execute(
                    select(IdempotencyKey).where(
                        IdempotencyKey.terminal_id == UUID(terminal["id"]),
                        IdempotencyKey.idempotency_key == idem_key,
                    )
                )
                .scalars()
                .all()
            )
            assert idem_rows == []
            orders = (
                session.execute(
                    select(Order).where(Order.terminal_id == UUID(terminal["id"]))
                )
                .scalars()
                .all()
            )
            assert orders == []

        inv = (await client.get(f"/api/v1/inventory/{product['id']}")).json()
        assert inv["stock_quantity"] == 5

        # Retrying with the exact same idempotency key after rollback succeeds cleanly!
        recovered = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": idem_key},
            json={
                "terminal_id": terminal["id"],
                "items": [{"product_id": product["id"], "quantity": 2}],
            },
        )
        assert recovered.status_code == 201
        assert (await client.get(f"/api/v1/inventory/{product['id']}")).json()["stock_quantity"] == 3

    asyncio.run(run())


@pytest.mark.postgres
def test_concurrent_duplicate_requests_never_double_charge_on_postgres(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    session_factory, client, prefix = pg_env

    async def setup() -> tuple[str, str]:
        t = await _register_terminal(client, code=f"{prefix}-DUPCONC", name="Dup Concurrent")
        p = await _create_stocked_product(
            client, sku=f"{prefix}-DUPPROD", name="Concurrent Idem Item", unit_price="7.50", stock=10
        )
        return t["id"], p["id"]

    terminal_id, product_id = asyncio.run(setup())
    shared_key = f"{prefix}-concurrent-dup"

    def send_duplicate(_idx: int) -> tuple[int, str]:
        async def call_api() -> tuple[int, str]:
            app = create_app()

            def override_db() -> Generator[Session, None, None]:
                s = session_factory()
                try:
                    yield s
                finally:
                    s.close()

            app.dependency_overrides[get_db_session] = override_db
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as local_client:
                res = await local_client.post(
                    "/api/v1/orders",
                    headers={"Idempotency-Key": shared_key},
                    json={
                        "terminal_id": terminal_id,
                        "items": [{"product_id": product_id, "quantity": 3}],
                    },
                )
                return res.status_code, res.json()["id"]

        return asyncio.run(call_api())

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send_duplicate, range(8)))

    assert all(status_code == 201 for status_code, _ in results)
    order_ids = {oid for _, oid in results}
    assert len(order_ids) == 1

    with session_factory() as session:
        inv = session.execute(
            select(Inventory).where(Inventory.product_id == UUID(product_id))
        ).scalar_one()
        assert inv.stock_quantity == 7
        orders = session.execute(
            select(Order).where(Order.terminal_id == UUID(terminal_id))
        ).scalars().all()
        assert len(orders) == 1


@pytest.mark.postgres
def test_five_terminals_concurrent_checkout_no_oversell_and_no_deadlocks(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    session_factory, client, prefix = pg_env

    async def setup() -> tuple[list[dict], dict, dict]:
        terminals = [
            await _register_terminal(client, code=f"{prefix}-POS0{i}", name=f"POS {i}")
            for i in range(1, 6)
        ]
        # Scarce item (stock=4) + abundant item (stock=30) to test contention and reversed order locking.
        scarce = await _create_stocked_product(
            client, sku=f"{prefix}-SCARCE", name="Scarce Item", unit_price="15.00", stock=4
        )
        abundant = await _create_stocked_product(
            client, sku=f"{prefix}-ABUND", name="Abundant Item", unit_price="2.00", stock=30
        )
        return terminals, scarce, abundant

    terminals, scarce, abundant = asyncio.run(setup())

    def checkout_worker(task_idx: int) -> int:
        terminal = terminals[task_idx % 5]
        # Alternate item list order across terminals to exercise deterministic lock sorting.
        items = (
            [
                {"product_id": scarce["id"], "quantity": 1},
                {"product_id": abundant["id"], "quantity": 2},
            ]
            if task_idx % 2 == 0
            else [
                {"product_id": abundant["id"], "quantity": 2},
                {"product_id": scarce["id"], "quantity": 1},
            ]
        )

        async def call_api() -> int:
            app = create_app()

            def override_db() -> Generator[Session, None, None]:
                s = session_factory()
                try:
                    yield s
                finally:
                    s.close()

            app.dependency_overrides[get_db_session] = override_db
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as local_client:
                res = await local_client.post(
                    "/api/v1/orders",
                    headers={"Idempotency-Key": f"{prefix}-race-{task_idx}"},
                    json={"terminal_id": terminal["id"], "items": items},
                )
                return res.status_code

        return asyncio.run(call_api())

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(checkout_worker, range(10)))

    assert statuses.count(201) == 4
    assert statuses.count(409) == 6

    with session_factory() as session:
        scarce_inv = session.execute(
            select(Inventory).where(Inventory.product_id == UUID(scarce["id"]))
        ).scalar_one()
        abundant_inv = session.execute(
            select(Inventory).where(Inventory.product_id == UUID(abundant["id"]))
        ).scalar_one()
        assert scarce_inv.stock_quantity == 0
        assert abundant_inv.stock_quantity == 22  # 30 - (4 * 2)

        scarce_movements = (
            session.execute(
                select(InventoryMovement).where(
                    InventoryMovement.product_id == UUID(scarce["id"]),
                    InventoryMovement.movement_type == "SALE",
                )
            )
            .scalars()
            .all()
        )
        assert len(scarce_movements) == 4
        assert sum(m.delta_quantity for m in scarce_movements) == -4


@pytest.mark.postgres
def test_order_retrieval_filtering_and_pagination(
    pg_env: tuple[sessionmaker[Session], httpx.AsyncClient, str],
) -> None:
    _session_factory, client, prefix = pg_env

    async def run() -> None:
        t1 = await _register_terminal(client, code=f"{prefix}-ORD-T1", name="T1")
        t2 = await _register_terminal(client, code=f"{prefix}-ORD-T2", name="T2")
        p1 = await _create_stocked_product(
            client, sku=f"{prefix}-ORD-P1", name="Order Prod", unit_price="5.00", stock=20
        )

        created_ids = []
        for idx in range(3):
            term = t1 if idx < 2 else t2
            res = await client.post(
                "/api/v1/orders",
                headers={"Idempotency-Key": f"{prefix}-list-{idx}"},
                json={
                    "terminal_id": term["id"],
                    "items": [{"product_id": p1["id"], "quantity": 1}],
                },
            )
            assert res.status_code == 201
            created_ids.append(res.json()["id"])

        filtered = await client.get(f"/api/v1/orders?terminal_code={prefix}-ORD-T1&limit=1&offset=0")
        assert filtered.status_code == 200
        body = filtered.json()
        assert body["pagination"] == {"total": 2, "limit": 1, "offset": 0}
        assert len(body["items"]) == 1
        assert body["items"][0]["terminal_code"] == f"{prefix}-ORD-T1"

        page2 = await client.get(f"/api/v1/orders?terminal_code={prefix}-ORD-T1&limit=1&offset=1")
        assert page2.status_code == 200
        assert len(page2.json()["items"]) == 1
        assert page2.json()["items"][0]["id"] != body["items"][0]["id"]

        fetched = await client.get(f"/api/v1/orders/{created_ids[0]}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == created_ids[0]

        missing = await client.get(f"/api/v1/orders/{uuid4()}")
        assert missing.status_code == 404

    asyncio.run(run())
