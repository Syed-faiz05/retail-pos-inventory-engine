from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.pos_terminal import PosTerminal


class TerminalRepository:
    """Data-access layer for PosTerminal records."""

    def get_by_id(self, session: Session, terminal_id: UUID) -> PosTerminal | None:
        stmt = select(PosTerminal).where(PosTerminal.id == terminal_id)
        return session.execute(stmt).scalar_one_or_none()

    def get_by_code(self, session: Session, terminal_code: str) -> PosTerminal | None:
        stmt = select(PosTerminal).where(PosTerminal.terminal_code == terminal_code)
        return session.execute(stmt).scalar_one_or_none()

    def list_paginated(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
    ) -> tuple[list[PosTerminal], int]:
        filters = []
        if is_active is not None:
            filters.append(PosTerminal.is_active == is_active)

        count_stmt = select(func.count(PosTerminal.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(session.execute(count_stmt).scalar_one())

        items_stmt = (
            select(PosTerminal)
            .where(*filters)
            .order_by(PosTerminal.terminal_code.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(session.execute(items_stmt).scalars().all())
        return items, total
