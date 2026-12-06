"""
Thread ID repository.

Provides deterministic thread ID generation extracted from ThreadManager
(sql_agent/thread_manager.py:get_thread_id_for_user).

A thread ID is a UUID5 derived from ``user_id + YYYY-MM-DD``.  This guarantees:
- Same user → same thread for the whole day.
- Different day → new thread automatically.
- No database round-trip needed to resolve the ID.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional


def get_deterministic_thread_id(
    user_id: str,
    target_date: Optional[date] = None,
) -> str:
    """
    Return a deterministic UUID string for *user_id* on *target_date*.

    Parameters
    ----------
    user_id:
        Any unique user identifier (e.g. email address).
    target_date:
        The date to scope the thread to.  Defaults to today (UTC).
    """
    day = target_date or datetime.utcnow().date()
    thread_key = f"{user_id}_{day.strftime('%Y-%m-%d')}"
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, thread_key))
