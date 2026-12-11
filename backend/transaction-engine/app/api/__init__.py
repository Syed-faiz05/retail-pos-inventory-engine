from app.api.health import router as health_router
from app.api.inventory import router as inventory_router
from app.api.orders import router as orders_router
from app.api.products import router as products_router
from app.api.terminals import router as terminals_router

__all__ = [
    "health_router",
    "inventory_router",
    "orders_router",
    "products_router",
    "terminals_router",
]
