from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.schemas.common import ErrorEnvelope
from app.schemas.order import OrderCreate, OrderListResponse, OrderResponse
from app.services.order_service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


def get_order_service() -> OrderService:
    return OrderService()


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Process an atomic POS checkout order",
    description=(
        "Validates terminal and active products, computes authoritative Decimal totals from "
        "PostgreSQL prices, locks inventory rows deterministically, prevents negative stock, "
        "creates order/items/SALE movements atomically, and enforces PostgreSQL idempotency."
    ),
    responses={
        404: {"model": ErrorEnvelope, "description": "Terminal or product not found"},
        409: {
            "model": ErrorEnvelope,
            "description": "Insufficient stock or idempotency key conflict",
        },
        422: {
            "model": ErrorEnvelope,
            "description": "Validation error or inactive terminal/product",
        },
    },
)
def create_order(
    payload: OrderCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: Session = Depends(get_db_session),
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    order_response, replayed = service.create_order(
        session,
        payload,
        header_idempotency_key=idempotency_key,
    )
    if replayed:
        response.headers["X-Idempotent-Replay"] = "true"
    return order_response


@router.get(
    "",
    response_model=OrderListResponse,
    status_code=status.HTTP_200_OK,
    summary="List processed orders",
    description="Returns paginated orders newest first with optional terminal or status filters.",
)
def list_orders(
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    terminal_id: UUID | None = Query(default=None, description="Filter by terminal UUID"),
    terminal_code: str | None = Query(default=None, description="Filter by terminal code"),
    order_status: str | None = Query(
        default=None, alias="status", description="Filter by order status"
    ),
    session: Session = Depends(get_db_session),
    service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    return service.list_orders(
        session,
        limit=limit,
        offset=offset,
        terminal_id=terminal_id,
        terminal_code=terminal_code,
        status=order_status,
    )


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Get order by ID",
    description="Retrieves a processed order with line items and terminal details.",
    responses={
        404: {"model": ErrorEnvelope, "description": "Order not found"},
    },
)
def get_order(
    order_id: UUID,
    session: Session = Depends(get_db_session),
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return service.get_order(session, order_id)
