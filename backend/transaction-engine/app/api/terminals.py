from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.schemas.common import ErrorEnvelope
from app.schemas.terminal import (
    TerminalCreate,
    TerminalListResponse,
    TerminalResponse,
)
from app.services.terminal_service import TerminalService

router = APIRouter(prefix="/api/v1/terminals", tags=["terminals"])


def get_terminal_service() -> TerminalService:
    return TerminalService()


@router.post(
    "",
    response_model=TerminalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a POS terminal",
    description="Creates a POS checkout terminal with a unique terminal_code (e.g., POS-01).",
    responses={
        409: {"model": ErrorEnvelope, "description": "Duplicate terminal_code"},
        422: {"model": ErrorEnvelope, "description": "Validation error"},
    },
)
def create_terminal(
    payload: TerminalCreate,
    session: Session = Depends(get_db_session),
    service: TerminalService = Depends(get_terminal_service),
) -> TerminalResponse:
    return service.create_terminal(session, payload)


@router.get(
    "",
    response_model=TerminalListResponse,
    status_code=status.HTTP_200_OK,
    summary="List POS terminals",
    description="Returns paginated POS terminals ordered by terminal_code.",
)
def list_terminals(
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    is_active: bool | None = Query(default=None, description="Filter by active status"),
    session: Session = Depends(get_db_session),
    service: TerminalService = Depends(get_terminal_service),
) -> TerminalListResponse:
    return service.list_terminals(
        session,
        limit=limit,
        offset=offset,
        is_active=is_active,
    )
