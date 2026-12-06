from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models.log_usage import LogUsage
from app.repositories.base import BaseRepository


class LogUsageRepository(BaseRepository[LogUsage]):
    def __init__(self, db: Session) -> None:
        super().__init__(LogUsage, db)

    def log_insert(self, usuario: str) -> None:
        self._db.add(LogUsage(Usuario=usuario))
        self._db.flush()
