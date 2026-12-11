import asyncio

import httpx
from pydantic import SecretStr
import pytest

from app.core.config import Settings
from app.main import create_app


def test_database_url_driver_normalization_preserves_secret() -> None:
    s1 = Settings(
        _env_file=None,
        DATABASE_URL=SecretStr("postgres://user:pw@db.neon.tech/retail?sslmode=require"),
    )
    assert s1.get_normalized_database_url() == "postgresql+psycopg://user:pw@db.neon.tech/retail?sslmode=require"
    assert "pw" not in repr(s1)

    s2 = Settings(
        _env_file=None,
        DATABASE_URL=SecretStr("postgresql://user:pw@db.neon.tech/retail?sslmode=require"),
    )
    assert s2.get_normalized_database_url() == "postgresql+psycopg://user:pw@db.neon.tech/retail?sslmode=require"


def test_internal_api_token_blocks_direct_access_and_hides_prod_docs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prod_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        INTERNAL_API_TOKEN=SecretStr("super-secret-internal-token-123456"),
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod_settings)

    app = create_app()

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # /health stays open for container/cloud health probes
            health = await client.get("/health")
            assert health.status_code == 200

            # /docs is blocked without token AND disabled (404) even with valid token in production
            docs_unauth = await client.get("/docs")
            assert docs_unauth.status_code == 403
            docs_auth = await client.get(
                "/docs",
                headers={"X-Internal-Token": "super-secret-internal-token-123456"},
            )
            assert docs_auth.status_code == 404

            # Direct request without X-Internal-Token is rejected
            blocked = await client.get("/api/v1/products")
            assert blocked.status_code == 403
            assert blocked.json()["error"]["code"] == "FORBIDDEN"

            # Valid X-Internal-Token passes the middleware (fails only on DB if unconfigured, not 403)
            wrong = await client.get("/api/v1/products", headers={"X-Internal-Token": "wrong"})
            assert wrong.status_code == 403

            allowed_health_db = await client.get(
                "/health/db",
                headers={"X-Internal-Token": "super-secret-internal-token-123456"},
            )
            assert allowed_health_db.status_code != 403

    asyncio.run(run())
