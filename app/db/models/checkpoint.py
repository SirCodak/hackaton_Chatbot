"""
ORM models for LangGraph checkpoint persistence tables.

Table names and schema are driven by app/core/config.py settings so they match
whatever the environment declares (CHECKPOINT_SCHEMA, CHECKPOINT_TABLE_NAME, etc.).
Base.metadata.create_all(engine) replaces the manual verify_checkpoint_tables()
from sql_agent/SQL/init_db.py.
"""
from sqlalchemy import Column, Integer, LargeBinary, String
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class CheckpointBase(DeclarativeBase):
    pass


class Checkpoint(CheckpointBase):
    __tablename__ = settings.CHECKPOINT_TABLE_NAME
    __table_args__ = {"schema": settings.CHECKPOINT_SCHEMA}

    thread_id = Column(String(100), primary_key=True, nullable=False)
    checkpoint_ns = Column(String(100), primary_key=True, nullable=False, default="")
    checkpoint_id = Column(String(100), primary_key=True, nullable=False)
    parent_checkpoint_id = Column(String(100), nullable=True)
    type = Column(String(255), nullable=True)
    checkpoint = Column(LargeBinary, nullable=False)
    metadata_ = Column("metadata", LargeBinary, nullable=False)


class CheckpointBlob(CheckpointBase):
    __tablename__ = settings.CHECKPOINT_BLOBS_TABLE_NAME
    __table_args__ = {"schema": settings.CHECKPOINT_SCHEMA}

    thread_id = Column(String(100), primary_key=True, nullable=False)
    checkpoint_ns = Column(String(100), primary_key=True, nullable=False, default="")
    checkpoint_id = Column(String(100), primary_key=True, nullable=False)
    blob_id = Column(String(100), primary_key=True, nullable=False)
    type = Column(String(255), nullable=False)
    blob = Column(LargeBinary, nullable=True)


class CheckpointWrite(CheckpointBase):
    __tablename__ = settings.CHECKPOINT_WRITES_TABLE_NAME
    __table_args__ = {"schema": settings.CHECKPOINT_SCHEMA}

    thread_id = Column(String(100), primary_key=True, nullable=False)
    checkpoint_ns = Column(String(100), primary_key=True, nullable=False, default="")
    checkpoint_id = Column(String(100), primary_key=True, nullable=False)
    task_id = Column(String(100), primary_key=True, nullable=False)
    idx = Column(Integer, primary_key=True, nullable=False)
    channel = Column(String(255), nullable=False)
    type = Column(String(255), nullable=True)
    value_ = Column("value", LargeBinary, nullable=True)
