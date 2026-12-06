"""
Database session management.

Provides:
- `engine`        – the default SQLAlchemy Engine built from AZURE_SQL_* settings.
- `SessionLocal`  – sessionmaker bound to `engine`.
- `get_db()`      – context-manager that yields a Session with auto-commit/rollback.

This replaces the hand-rolled ConnectionPool in sql_agent/SQL/config_sql.py.
SQLAlchemy's built-in pool handles connection recycling, pre-ping validation, and
overflow limits without custom threading primitives.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
engine = create_engine(
    settings.build_azure_sql_url(),
    pool_size=5,
    max_overflow=0,
    pool_pre_ping=True,      # validates connections before use (replaces _is_connection_valid)
    pool_recycle=1800,       # recycle connections after 30 min to avoid stale TCP state
    connect_args={
        "timeout": 30,       # QUERY_TIMEOUT equivalent
        "login_timeout": 15, # LOGIN_TIMEOUT equivalent
        # "as_dict": True,     # keeps pymssql row-as-dict behaviour used elsewhere
    },
)

# ---------------------------------------------------------------------------
# Session factory
# ---------------------------------------------------------------------------
SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


# ---------------------------------------------------------------------------
# Dependency / context manager
# ---------------------------------------------------------------------------
@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Yield a database session, committing on success and rolling back on error."""
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
