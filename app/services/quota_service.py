"""
QuotaService — migrated from src/quota_service.py.

The public contract (validate_and_reserve, rollback, get_quota, update_quota)
is identical to the original so src/dependencies.py keeps working unchanged
during Part 2.

Each method opens its own short-lived Session via get_db() and commits/rolls
back automatically.  This keeps the service stateless and thread-safe.
"""
from __future__ import annotations

from typing import Optional

from app.core.exceptions import QuotaExceededException
from app.db.session import get_db
from app.repositories.quota import QuotaRepository


class QuotaService:

    def validate_and_reserve(self) -> None:
        """
        Ensure the global quota row exists, then atomically reserve 1 interaction.
        Raises QuotaExceededException if the quota is exhausted.
        """
        with get_db() as db:
            repo = QuotaRepository(db)
            repo.upsert_default()
            success = repo.reserve_interaction()
            if not success:
                quota = repo.get_quota()
                remaining = quota["Interacciones_Restantes"] if quota else 0
                raise QuotaExceededException(Interacciones_Restantes=remaining)

    def rollback(self) -> None:
        """Return 1 interaction to the global pool when the agent fails."""
        with get_db() as db:
            repo = QuotaRepository(db)
            repo.restore_interaction()

    def get_quota(self) -> Optional[dict]:
        with get_db() as db:
            repo = QuotaRepository(db)
            return repo.get_quota()

    def update_quota(
        self,
        Limite_Interacciones: Optional[int] = None,
        Interacciones_Restantes: Optional[int] = None,
    ) -> None:
        with get_db() as db:
            repo = QuotaRepository(db)
            repo.update_quota(
                Limite_Interacciones=Limite_Interacciones,
                Interacciones_Restantes=Interacciones_Restantes,
            )
