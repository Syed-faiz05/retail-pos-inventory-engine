from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.schemas.common import ErrorEnvelope
from app.schemas.inventory import (
    InventoryAdjustmentRequest,
    InventoryAdjustmentResponse,
    InventoryListResponse,
    InventoryMovementListResponse,
    InventoryResponse,
)
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


def get_inventory_service() -> InventoryService:
    return InventoryService()


@router.get(
    "",
    response_model=InventoryListResponse,
    status_code=status.HTTP_200_OK,
    summary="List inventory balances",
    description="Returns paginated inventory balances ordered by SKU.",
)
def list_inventory(
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive SKU or product name substring filter",
    ),
    session: Session = Depends(get_db_session),
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryListResponse:
    return service.list_inventory(session, limit=limit, offset=offset, search=search)


@router.get(
    "/{product_id}",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get product inventory",
    description="Retrieves live stock quantity and version for a single product.",
    responses={
        404: {"model": ErrorEnvelope, "description": "Product inventory not found"},
    },
)
def get_inventory(
    product_id: UUID,
    session: Session = Depends(get_db_session),
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryResponse:
    return service.get_inventory(session, product_id)


@router.post(
    "/adjustments",
    response_model=InventoryAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Adjust inventory stock atomically",
    description=(
        "Performs an atomic stock addition or reduction with row-level locking, "
        "prevents negative stock, requires an audit reason, and records an immutable "
        "entry in inventory_movements."
    ),
    responses={
        404: {"model": ErrorEnvelope, "description": "Product or terminal not found"},
        409: {"model": ErrorEnvelope, "description": "Insufficient stock for reduction"},
        422: {"model": ErrorEnvelope, "description": "Validation error or inactive terminal"},
    },
)
def adjust_inventory(
    payload: InventoryAdjustmentRequest,
    session: Session = Depends(get_db_session),
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryAdjustmentResponse:
    return service.adjust_inventory(session, payload)


@router.get(
    "/{product_id}/movements",
    response_model=InventoryMovementListResponse,
    status_code=status.HTTP_200_OK,
    summary="List inventory movement history",
    description="Returns paginated stock audit movements for a product, newest first.",
    responses={
        404: {"model": ErrorEnvelope, "description": "Product inventory not found"},
    },
)
def list_inventory_movements(
    product_id: UUID,
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    session: Session = Depends(get_db_session),
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryMovementListResponse:
    return service.list_movements(session, product_id, limit=limit, offset=offset)
