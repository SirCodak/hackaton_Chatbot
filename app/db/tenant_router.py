"""
Tenant router for multi-tenant database connections.

Reads `tenants.json` from the project root (optional).  If the file does not
exist, or a requested tenant_id is "default", falls back to the AZURE_SQL_*
environment variables via app/db/session.py's default engine.

Each unique tenant gets its own SQLAlchemy Engine cached in memory for the
lifetime of the process.

Usage
-----
    from app.db.tenant_router import get_engine_for_tenant

    engine = get_engine_for_tenant("default")        # uses env vars
    engine = get_engine_for_tenant("client_acme")    # uses tenants.json entry
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine

from app.core.config import settings
from app.core.exceptions import TenantNotFoundError

# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------
_TENANTS_FILE = Path(__file__).resolve().parents[2] / "tenants.json"
_engine_cache: dict[str, Engine] = {}
_cache_lock = threading.Lock()


def _load_tenant_config(tenant_id: str) -> dict[str, Any] | None:
    """Return the raw config dict for *tenant_id* from tenants.json, or None."""
    if not _TENANTS_FILE.exists():
        return None
    try:
        data: dict[str, Any] = json.loads(_TENANTS_FILE.read_text(encoding="utf-8"))
        return data.get(tenant_id)
    except (json.JSONDecodeError, OSError):
        return None


def _build_engine_from_config(cfg: dict[str, Any]) -> Engine:
    url = (
        f"mssql+pymssql://{cfg['user']}:{cfg['password']}"
        f"@{cfg['server']}:{cfg.get('port', 1433)}/{cfg['database']}"
    )
    return create_engine(
        url,
        pool_size=cfg.get("pool_size", 5),
        max_overflow=0,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={
            "timeout": 30,
            "login_timeout": 15,
            "as_dict": True,
        },
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def get_engine_for_tenant(tenant_id: str = "default") -> Engine:
    """
    Return (or create and cache) a SQLAlchemy Engine for *tenant_id*.

    - ``"default"`` → engine built from AZURE_SQL_* environment variables.
    - Any other key  → looked up in ``tenants.json``; raises TenantNotFoundError
      if the entry is missing.
    """
    with _cache_lock:
        if tenant_id in _engine_cache:
            return _engine_cache[tenant_id]

        if tenant_id == "default":
            from app.db.session import engine as _default_engine
            _engine_cache["default"] = _default_engine
            return _default_engine

        cfg = _load_tenant_config(tenant_id)
        if cfg is None:
            raise TenantNotFoundError(tenant_id)

        new_engine = _build_engine_from_config(cfg)
        _engine_cache[tenant_id] = new_engine
        return new_engine
