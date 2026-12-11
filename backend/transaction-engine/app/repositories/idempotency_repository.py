from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.models.idempotency_key import IdempotencyKey


class IdempotencyRepository:
    """PostgreSQL-backed idempotency ledger using atomic INSERT ... ON CONFLICT."""

    def claim_or_fetch_existing(
        self,
        session: Session,
        *,
        terminal_id: UUID,
        idempotency_key: str,
        request_hash: str,
    ) -> tuple[IdempotencyKey | None, IdempotencyKey | None]:
        """Atomically claim a new idempotency slot or return the committed existing record.

        Returns ``(claimed_row, None)`` when this transaction owns the new key, or
        ``(None, existing_row)`` when a committed row already exists for
        ``(terminal_id, idempotency_key)``.
        """
        dialect_name = session.get_bind().dialect.name
        values = {
            "terminal_id": terminal_id,
            "idempotency_key": idempotency_key,
            "request_hash": request_hash,
            "status": "IN_PROGRESS",
        }

        if dialect_name == "postgresql":
            stmt = (
                postgresql.insert(IdempotencyKey)
                .values(**values)
                .on_conflict_do_nothing(
                    index_elements=["terminal_id", "idempotency_key"]
                )
                .returning(IdempotencyKey.id)
            )
            inserted_id = session.execute(stmt).scalar_one_or_none()
        elif dialect_name == "sqlite":
            stmt = (
                sqlite.insert(IdempotencyKey)
                .values(**values)
                .on_conflict_do_nothing(
                    index_elements=["terminal_id", "idempotency_key"]
                )
                .returning(IdempotencyKey.id)
            )
            inserted_id = session.execute(stmt).scalar_one_or_none()
        else:
            existing = self.get_by_terminal_and_key(
                session, terminal_id=terminal_id, idempotency_key=idempotency_key
            )
            if existing is not None:
                return None, existing
            row = IdempotencyKey(**values)
            session.add(row)
            session.flush()
            return row, None

        if inserted_id is not None:
            claimed = session.execute(
                select(IdempotencyKey).where(IdempotencyKey.id == inserted_id)
            ).scalar_one()
            return claimed, None

        existing = self.get_by_terminal_and_key(
            session,
            terminal_id=terminal_id,
            idempotency_key=idempotency_key,
            for_update=True,
        )
        return None, existing

    def get_by_terminal_and_key(
        self,
        session: Session,
        *,
        terminal_id: UUID,
        idempotency_key: str,
        for_update: bool = False,
    ) -> IdempotencyKey | None:
        stmt = select(IdempotencyKey).where(
            IdempotencyKey.terminal_id == terminal_id,
            IdempotencyKey.idempotency_key == idempotency_key,
        )
        if for_update:
            stmt = stmt.with_for_update(of=IdempotencyKey)
        return session.execute(stmt).scalar_one_or_none()
