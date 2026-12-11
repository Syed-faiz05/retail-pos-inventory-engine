import hmac

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.inventory import router as inventory_router
from app.api.orders import router as orders_router
from app.api.products import router as products_router
from app.api.terminals import router as terminals_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.app_env == "production"

    application = FastAPI(
        title="Retail POS Transaction Engine",
        description="Authoritative FastAPI + SQLAlchemy 2.x service for Retail POS inventory and transactions.",
        version="0.1.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if is_prod else "/openapi.json",
    )

    @application.middleware("http")
    async def verify_internal_token(request: Request, call_next):  # type: ignore[no-untyped-def]
        configured = get_settings().internal_api_token
        if configured is not None and request.url.path != "/health":
            provided = request.headers.get("x-internal-token", "")
            expected = configured.get_secret_value()
            if not provided or not hmac.compare_digest(provided, expected):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "error": {
                            "code": "FORBIDDEN",
                            "message": "Direct access to internal transaction engine is denied.",
                        }
                    },
                )
        return await call_next(request)

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(terminals_router)
    application.include_router(products_router)
    application.include_router(inventory_router)
    application.include_router(orders_router)
    return application


app = create_app()
