from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.schemas.common import ErrorEnvelope
from app.schemas.product import (
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
)
from app.services.product_service import ProductService

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def get_product_service() -> ProductService:
    return ProductService()


@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a catalog product",
    description=(
        "Creates a new product with a unique SKU and initializes its 1:1 inventory "
        "record at stock_quantity=0. Use POST /api/v1/inventory/adjustments to add stock."
    ),
    responses={
        409: {"model": ErrorEnvelope, "description": "Duplicate product SKU"},
        422: {"model": ErrorEnvelope, "description": "Validation error"},
    },
)
def create_product(
    payload: ProductCreate,
    session: Session = Depends(get_db_session),
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    return service.create_product(session, payload)


@router.get(
    "",
    response_model=ProductListResponse,
    status_code=status.HTTP_200_OK,
    summary="List products",
    description="Returns paginated catalog products with optional active-status and SKU/name search filters.",
)
def list_products(
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    is_active: bool | None = Query(default=None, description="Filter by active status"),
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive SKU or name substring filter",
    ),
    session: Session = Depends(get_db_session),
    service: ProductService = Depends(get_product_service),
) -> ProductListResponse:
    return service.list_products(
        session,
        limit=limit,
        offset=offset,
        is_active=is_active,
        search=search,
    )


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Get product by ID",
    description="Retrieves a single catalog product and its current stock quantity.",
    responses={
        404: {"model": ErrorEnvelope, "description": "Product not found"},
    },
)
def get_product(
    product_id: UUID,
    session: Session = Depends(get_db_session),
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    return service.get_product(session, product_id)


@router.patch(
    "/{product_id}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Update product details",
    description="Partially updates product name, unit_price, or is_active status.",
    responses={
        404: {"model": ErrorEnvelope, "description": "Product not found"},
        422: {"model": ErrorEnvelope, "description": "Validation error"},
    },
)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    session: Session = Depends(get_db_session),
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    return service.update_product(session, product_id, payload)
