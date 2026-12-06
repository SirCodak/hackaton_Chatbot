from __future__ import annotations

import warnings
from typing import Optional

from langchain_community.utilities import SQLDatabase
from sqlalchemy import Engine, create_engine

from app.core.config import settings


def build_sql_database(engine: Optional[Engine] = None) -> SQLDatabase:
    """
    Build a LangChain SQLDatabase instance.

    Parameters
    ----------
    engine:
        Optional pre-built SQLAlchemy Engine (e.g. from tenant_router).
        If None, a new engine is created from AZURE_SQL_* settings.
    """
    warnings.filterwarnings(
        "ignore",
        message=".*Cannot correctly sort tables.*",
        category=UserWarning,
    )

    if engine is None:
        engine = create_engine(
            settings.build_azure_sql_url(),
            pool_pre_ping=True,
        )

    return SQLDatabase(
        engine=engine,
        schema=settings.AZURE_SQL_SCHEMA,
        include_tables=[settings.AZURE_SQL_TABLE] if settings.AZURE_SQL_TABLE else None,
        view_support=True,
    )
