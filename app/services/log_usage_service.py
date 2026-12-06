from __future__ import annotations

import logging

from app.db.session import get_db
from app.repositories.log_usage import LogUsageRepository

logger = logging.getLogger(__name__)


class LogUsageService:

    def log_usage(self, usuario: str) -> None:
        try:
            with get_db() as db:
                repo = LogUsageRepository(db)
                repo.log_insert(usuario)
        except Exception:
            logger.exception("Failed to write LOG_USAGE entry for usuario=%r", usuario)
