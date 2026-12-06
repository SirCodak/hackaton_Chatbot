"""
Generic synchronous BaseRepository.

Subclasses bind a SQLAlchemy model and receive a Session at construction time,
keeping repositories fully decoupled from the engine and from FastAPI's DI layer.

Example
-------
    class QuotaRepository(BaseRepository[UserQuota]):
        def __init__(self, db: Session):
            super().__init__(UserQuota, db)
"""
from __future__ import annotations

from typing import Any, Generic, Optional, Type, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

T = TypeVar("T")


class BaseRepository(Generic[T]):
    def __init__(self, model: Type[T], db: Session) -> None:
        self._model = model
        self._db = db

    # ── Read ─────────────────────────────────────────────────────────────────

    def get(self, id: Any) -> Optional[T]:
        """Return the row whose primary key equals *id*, or None."""
        return self._db.get(self._model, id)

    def get_all(self) -> list[T]:
        """Return every row for this model."""
        return list(self._db.execute(select(self._model)).scalars().all())

    # ── Write ─────────────────────────────────────────────────────────────────

    def create(self, obj_in: dict[str, Any]) -> T:
        """Insert a new row from a plain dict and return the persisted instance."""
        db_obj = self._model(**obj_in)
        self._db.add(db_obj)
        self._db.flush()   # populate server-generated defaults without committing
        self._db.refresh(db_obj)
        return db_obj

    def update(self, db_obj: T, obj_in: dict[str, Any]) -> T:
        """Apply *obj_in* fields to an existing ORM instance and flush."""
        for field, value in obj_in.items():
            setattr(db_obj, field, value)
        self._db.flush()
        self._db.refresh(db_obj)
        return db_obj

    def delete(self, id: Any) -> None:
        """Delete the row identified by *id* (no-op if not found)."""
        db_obj = self.get(id)
        if db_obj is not None:
            self._db.delete(db_obj)
            self._db.flush()
