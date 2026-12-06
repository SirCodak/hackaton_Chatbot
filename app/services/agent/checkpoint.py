"""
AzureSQLCheckpointSaver — migrated from sql_agent/checkpoint_config.py.

Connection strategy
-------------------
Uses ``engine.raw_connection()`` from the SQLAlchemy engine defined in
app/db/session.py. The engine is configured WITHOUT ``as_dict=True`` (which would
break SQLAlchemy introspection) but cursor rows are manually converted to dicts
via _row_to_dict() helper so all existing row-as-dict accesses
(``result['checkpoint']``, ``result['metadata']``, etc.) remain intact.

SQLAlchemy returns the connection to its internal pool when ``conn.close()`` is
called, so there is no manual pool management needed here.
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)

from app.core.config import settings
from app.db.session import engine


def _raw_conn():
    """Return a raw pymssql connection from the SQLAlchemy pool."""
    return engine.raw_connection()


def _row_to_dict(row: Tuple, cursor) -> Dict[str, Any]:
    """Convert a pymssql row tuple to a dict using cursor.description."""
    if row is None:
        return None
    return {cursor.description[i][0]: row[i] for i in range(len(row))}


class AzureSQLCheckpointSaver(BaseCheckpointSaver):

    def _serialize_checkpoint_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        def serialize_value(obj):
            if obj is None:
                return None
            elif hasattr(obj, "model_dump"):
                try:
                    return obj.model_dump()
                except Exception:
                    return str(obj)
            elif hasattr(obj, "dict"):
                try:
                    return obj.dict()
                except Exception:
                    return str(obj)
            elif hasattr(obj, "__class__") and "Send" in str(type(obj)):
                return {"_type": "Send", "_repr": str(obj)}
            elif isinstance(obj, (str, int, float, bool)):
                return obj
            elif isinstance(obj, (list, tuple)):
                return [serialize_value(item) for item in obj]
            elif isinstance(obj, dict):
                return {k: serialize_value(v) for k, v in obj.items()}
            elif hasattr(obj, "__dict__"):
                try:
                    return {k: serialize_value(v) for k, v in obj.__dict__.items()}
                except Exception:
                    return str(obj)
            else:
                return str(obj)

        return serialize_value(data)

    # ── Read ──────────────────────────────────────────────────────────────────

    def get(self, config: Dict[str, Any]) -> Optional[Checkpoint]:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")

        conn = None
        try:
            conn = _raw_conn()
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT TOP 1 checkpoint_id, parent_checkpoint_id, [checkpoint], metadata
                FROM {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                WHERE thread_id = %s AND checkpoint_ns = %s
                ORDER BY checkpoint_id DESC
                """,
                (thread_id, checkpoint_ns),
            )
            result = cursor.fetchone()
            if result:
                result = _row_to_dict(result, cursor)
                checkpoint_data = (
                    json.loads(result["checkpoint"].decode("utf-16"))
                    if result["checkpoint"]
                    else {}
                )
                metadata = (
                    json.loads(result["metadata"].decode("utf-16"))
                    if result["metadata"]
                    else {}
                )
                return Checkpoint(
                    v=1,
                    id=result["checkpoint_id"],
                    ts=metadata.get("ts", ""),
                    channel_values=checkpoint_data.get("channel_values", {}),
                    channel_versions=checkpoint_data.get("channel_versions", {}),
                    versions_seen=checkpoint_data.get("versions_seen", {}),
                    pending_sends=checkpoint_data.get("pending_sends", []),
                )
        except Exception as e:
            print(f"Error retrieving checkpoint: {e}")
        finally:
            if conn:
                conn.close()
        return None

    def get_tuple(self, config: Dict[str, Any]) -> Optional[CheckpointTuple]:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"].get("checkpoint_id")

        conn = None
        try:
            conn = _raw_conn()
            cursor = conn.cursor()
            if checkpoint_id:
                cursor.execute(
                    f"""
                    SELECT checkpoint_id, parent_checkpoint_id, [checkpoint], metadata
                    FROM {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                    WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s
                    """,
                    (thread_id, checkpoint_ns, checkpoint_id),
                )
            else:
                cursor.execute(
                    f"""
                    SELECT TOP 1 checkpoint_id, parent_checkpoint_id, [checkpoint], metadata
                    FROM {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                    WHERE thread_id = %s AND checkpoint_ns = %s
                    ORDER BY checkpoint_id DESC
                    """,
                    (thread_id, checkpoint_ns),
                )
            result = cursor.fetchone()
            if result:
                result = _row_to_dict(result, cursor)
                checkpoint_data = (
                    json.loads(result["checkpoint"].decode("utf-16"))
                    if result["checkpoint"]
                    else {}
                )
                metadata = (
                    json.loads(result["metadata"].decode("utf-16"))
                    if result["metadata"]
                    else {}
                )
                checkpoint = Checkpoint(
                    v=1,
                    id=result["checkpoint_id"],
                    ts=metadata.get("ts", ""),
                    channel_values=checkpoint_data.get("channel_values", {}),
                    channel_versions=checkpoint_data.get("channel_versions", {}),
                    versions_seen=checkpoint_data.get("versions_seen", {}),
                    pending_sends=checkpoint_data.get("pending_sends", []),
                )
                return CheckpointTuple(
                    config=config,
                    checkpoint=checkpoint,
                    metadata=CheckpointMetadata(**metadata),
                    parent_config=None,
                )
        except Exception as e:
            print(f"Error retrieving checkpoint tuple: {e}")
        finally:
            if conn:
                conn.close()
        return None

    def list(
        self,
        config: Dict[str, Any],
        *,
        filter: Optional[Dict[str, Any]] = None,
        before: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[CheckpointMetadata]:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")

        conn = None
        try:
            conn = _raw_conn()
            cursor = conn.cursor()
            query_parts = [
                f"""
                SELECT checkpoint_id, parent_checkpoint_id, type, metadata
                FROM {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                WHERE thread_id = %s AND checkpoint_ns = %s
                """
            ]
            params: list = [thread_id, checkpoint_ns]

            if before:
                query_parts.append("AND checkpoint_id < %s")
                params.append(before)

            query_parts.append("ORDER BY checkpoint_id DESC")

            if limit:
                query_parts.append(f"OFFSET 0 ROWS FETCH NEXT {limit} ROWS ONLY")

            cursor.execute(" ".join(query_parts), params)
            results = cursor.fetchall()

            checkpoints = []
            for result in results:
                result = _row_to_dict(result, cursor)
                metadata = (
                    json.loads(result["metadata"].decode("utf-16"))
                    if result["metadata"]
                    else {}
                )
                checkpoints.append(
                    CheckpointMetadata(
                        config=config,
                        checkpoint_id=result["checkpoint_id"],
                        parent_checkpoint_id=result["parent_checkpoint_id"],
                        **metadata,
                    )
                )
            return checkpoints
        except Exception as e:
            print(f"Error listing checkpoints: {e}")
        finally:
            if conn:
                conn.close()
        return []

    # ── Write ─────────────────────────────────────────────────────────────────

    def put(
        self,
        config: Dict[str, Any],
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: Dict[str, Any],
    ) -> None:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")

        conn = None
        try:
            conn = _raw_conn()
            cursor = conn.cursor()

            if isinstance(checkpoint, dict):
                checkpoint_id = checkpoint.get("id", str(uuid.uuid4()))
                checkpoint_data = self._serialize_checkpoint_data(checkpoint)
            else:
                checkpoint_id = getattr(checkpoint, "id", str(uuid.uuid4()))
                checkpoint_data = self._serialize_checkpoint_data(
                    {
                        "channel_values": getattr(checkpoint, "channel_values", {}),
                        "channel_versions": getattr(checkpoint, "channel_versions", {}),
                        "versions_seen": getattr(checkpoint, "versions_seen", {}),
                        "pending_sends": getattr(checkpoint, "pending_sends", []),
                    }
                )

            checkpoint_json = json.dumps(checkpoint_data)
            metadata_json = json.dumps(dict(metadata) if metadata else {})

            cursor.execute(
                f"""
                IF EXISTS (
                    SELECT 1 FROM {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                    WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s
                )
                    UPDATE {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                    SET [checkpoint] = CONVERT(varbinary(max), %s),
                        metadata     = CONVERT(varbinary(max), %s)
                    WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s
                ELSE
                    INSERT INTO {settings.CHECKPOINT_SCHEMA}.{settings.CHECKPOINT_TABLE_NAME}
                        (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, [checkpoint], metadata)
                    VALUES (%s, %s, %s, %s, %s, CONVERT(varbinary(max), %s), CONVERT(varbinary(max), %s))
                """,
                (
                    thread_id, checkpoint_ns, checkpoint_id,
                    checkpoint_json, metadata_json,
                    thread_id, checkpoint_ns, checkpoint_id,
                    thread_id, checkpoint_ns, checkpoint_id, None, "checkpoint",
                    checkpoint_json, metadata_json,
                ),
            )
            conn.commit()
        except Exception as e:
            print(f"Checkpoint save error: {e}")
        finally:
            if conn:
                conn.close()

    def put_writes(
        self,
        config: Dict[str, Any],
        writes: List[Tuple[str, Any]],
        task_id: str,
    ) -> None:
        pass

    # ── Async shims (delegate to sync) ────────────────────────────────────────

    async def aget(self, config: Dict[str, Any]) -> Optional[Checkpoint]:
        return self.get(config)

    async def aget_tuple(self, config: Dict[str, Any]) -> Optional[CheckpointTuple]:
        return self.get_tuple(config)

    async def aput(
        self,
        config: Dict[str, Any],
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: Dict[str, Any],
    ) -> None:
        return self.put(config, checkpoint, metadata, new_versions)

    async def alist(
        self,
        config: Dict[str, Any],
        *,
        filter: Optional[Dict[str, Any]] = None,
        before: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[CheckpointMetadata]:
        return self.list(config, filter=filter, before=before, limit=limit)

    async def aput_writes(
        self,
        config: Dict[str, Any],
        writes: List[Tuple[str, Any]],
        task_id: str,
    ) -> None:
        return self.put_writes(config, writes, task_id)


def create_azure_checkpoint_saver() -> AzureSQLCheckpointSaver:
    return AzureSQLCheckpointSaver()
