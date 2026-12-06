"""
QuotaRepository — refactored from src/quota_repository.py.

Uses SQLAlchemy instead of raw pymssql cursors.

Design decisions
----------------
* ``upsert_default``, ``get_quota``, ``update_quota`` use the ORM (select / update
  expressions) because they are straightforward reads/writes.

* ``reserve_interaction`` and ``restore_interaction`` keep ``db.execute(text(...))``
  because the UPDATE is conditionally atomic using SQL-Server-specific
  ``DATEFROMPARTS`` and a WHERE clause that guards against over-decrement.
  Rewriting this with pure ORM expressions would require a SELECT + UPDATE pair
  which loses atomicity.  Raw SQL with bound parameters is safe here (no user
  input reaches the query).

* The Session is injected at construction time.  The caller (QuotaService or a
  FastAPI dependency) owns the transaction boundaries (commit / rollback).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.db.models.quota import UserQuota
from app.repositories.base import BaseRepository

DEFAULT_LIMIT = 50
GLOBAL_QUOTA_KEY = "__global__"


class QuotaRepository(BaseRepository[UserQuota]):
    def __init__(self, db: Session) -> None:
        super().__init__(UserQuota, db)

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _current_month_start(self) -> date:
        today = date.today()
        return today.replace(day=1)

    # ── Public API ────────────────────────────────────────────────────────────

    def upsert_default(self) -> None:
        """Insert the global quota row if it does not already exist."""
        existing = self._db.execute(
            select(UserQuota).where(UserQuota.user_id == GLOBAL_QUOTA_KEY)
        ).scalar_one_or_none()

        if existing is None:
            self._db.add(
                UserQuota(
                    user_id=GLOBAL_QUOTA_KEY,
                    Interacciones_Restantes=DEFAULT_LIMIT,
                    Limite_Interacciones=DEFAULT_LIMIT,
                    Inicio_Cuota_Mensual=self._current_month_start(),
                )
            )
            self._db.flush()

    def reserve_interaction(self) -> bool:
        """
        Atomically consume 1 global interaction.

        Resets the counter if the stored Inicio_Cuota_Mensual is before the
        current month (SQL Server DATEFROMPARTS keeps this atomic).

        Returns True if the reservation succeeded, False if quota is exhausted.
        """
        result = self._db.execute(
            text("""
                UPDATE PERSISTENCE_IA.USER_QUOTAS
                SET
                    Interacciones_Restantes = CASE
                        WHEN Inicio_Cuota_Mensual < DATEFROMPARTS(YEAR(GETUTCDATE()), MONTH(GETUTCDATE()), 1)
                            THEN Limite_Interacciones - 1
                        ELSE Interacciones_Restantes - 1
                    END,
                    Inicio_Cuota_Mensual = DATEFROMPARTS(YEAR(GETUTCDATE()), MONTH(GETUTCDATE()), 1),
                    Ultima_Actualizacion  = GETUTCDATE()
                WHERE user_id = :key
                  AND (
                      Inicio_Cuota_Mensual < DATEFROMPARTS(YEAR(GETUTCDATE()), MONTH(GETUTCDATE()), 1)
                      OR Interacciones_Restantes > 0
                  )
            """),
            {"key": GLOBAL_QUOTA_KEY},
        )
        self._db.flush()
        return result.rowcount == 1

    def restore_interaction(self) -> None:
        """Return 1 interaction to the global pool (logical rollback on agent failure)."""
        self._db.execute(
            text("""
                UPDATE PERSISTENCE_IA.USER_QUOTAS
                SET Interacciones_Restantes = Interacciones_Restantes + 1,
                    Ultima_Actualizacion = GETUTCDATE()
                WHERE user_id = :key
            """),
            {"key": GLOBAL_QUOTA_KEY},
        )
        self._db.flush()

    def get_quota(self) -> Optional[dict]:
        """Return the current global quota row as a plain dict, or None."""
        row = self._db.execute(
            select(UserQuota).where(UserQuota.user_id == GLOBAL_QUOTA_KEY)
        ).scalar_one_or_none()

        if row is None:
            return None
        return {
            "Interacciones_Restantes": row.Interacciones_Restantes,
            "Limite_Interacciones": row.Limite_Interacciones,
            "Inicio_Cuota_Mensual": row.Inicio_Cuota_Mensual,
            "Ultima_Actualizacion": row.Ultima_Actualizacion,
        }

    def update_quota(
        self,
        Limite_Interacciones: Optional[int] = None,
        Interacciones_Restantes: Optional[int] = None,
    ) -> None:
        """Update the global limit and/or remaining count (admin operation)."""
        if Limite_Interacciones is None and Interacciones_Restantes is None:
            return

        values: dict = {}
        if Limite_Interacciones is not None:
            values["Limite_Interacciones"] = Limite_Interacciones
        if Interacciones_Restantes is not None:
            values["Interacciones_Restantes"] = Interacciones_Restantes

        self._db.execute(
            update(UserQuota)
            .where(UserQuota.user_id == GLOBAL_QUOTA_KEY)
            .values(**values)
        )
        self._db.flush()
