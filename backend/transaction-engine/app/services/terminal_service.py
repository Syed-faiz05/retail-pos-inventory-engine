from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DuplicateResourceError
from app.models.pos_terminal import PosTerminal
from app.repositories.terminal_repository import TerminalRepository
from app.schemas.common import PaginationMeta
from app.schemas.terminal import (
    TerminalCreate,
    TerminalListResponse,
    TerminalResponse,
)


class TerminalService:
    """Business logic for POS terminal registration and listing."""

    def __init__(self, repository: TerminalRepository | None = None) -> None:
        self._repo = repository or TerminalRepository()

    def create_terminal(
        self, session: Session, payload: TerminalCreate
    ) -> TerminalResponse:
        existing = self._repo.get_by_code(session, payload.terminal_code)
        if existing is not None:
            raise DuplicateResourceError(
                f"POS terminal '{payload.terminal_code}' already exists.",
                details={"terminal_code": payload.terminal_code},
            )

        terminal = PosTerminal(
            terminal_code=payload.terminal_code,
            name=payload.name,
            is_active=payload.is_active,
        )
        try:
            session.add(terminal)
            session.commit()
            session.refresh(terminal)
        except IntegrityError as exc:
            session.rollback()
            raise DuplicateResourceError(
                f"POS terminal '{payload.terminal_code}' already exists.",
                details={"terminal_code": payload.terminal_code},
            ) from exc
        except Exception:
            session.rollback()
            raise

        return TerminalResponse.model_validate(terminal)

    def list_terminals(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
    ) -> TerminalListResponse:
        items, total = self._repo.list_paginated(
            session,
            limit=limit,
            offset=offset,
            is_active=is_active,
        )
        return TerminalListResponse(
            items=[TerminalResponse.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )
