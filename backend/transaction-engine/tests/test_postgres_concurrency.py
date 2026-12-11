import asyncio
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db_session
from app.main import create_app


_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
if _ROOT_ENV.exists():
    load_dotenv(_ROOT_ENV, override=False)


def _get_postgres_test_url() -> str | None:
    return os.getenv("POSTGRES_TEST_URL")


@pytest.mark.postgres
def test_postgres_concurrent_inventory_adjustments_with_row_locking() -> None:
    """Runs real concurrent adjustments against PostgreSQL using SELECT ... FOR UPDATE."""
    postgres_test_url = _get_postgres_test_url()
    if not postgres_test_url:
        pytest.skip("POSTGRES_TEST_URL is not set; live PostgreSQL concurrency not tested.")

    engine = create_engine(postgres_test_url, pool_size=15, max_overflow=10, future=True)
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
    sku = f"PG-CONC-{uuid4().hex[:8]}"

    async def seed_product() -> str:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            created = await client.post(
                "/api/v1/products",
                json={"sku": sku, "name": "Postgres Concurrent Item", "unit_price": "9.50"},
            )
            assert created.status_code == 201
            product_id = str(created.json()["id"])

            seeded = await client.post(
                "/api/v1/inventory/adjustments",
                json={
                    "product_id": product_id,
                    "delta_quantity": 5,
                    "reason": "Seed stock for PostgreSQL concurrency test",
                },
            )
            assert seeded.status_code == 201
            return product_id

    product_id = asyncio.run(seed_product())

    def worker(idx: int) -> int:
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
                        "reason": f"PG concurrent deduction #{idx}",
                    },
                )
                return res.status_code

        return asyncio.run(call_api())

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(worker, range(10)))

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
