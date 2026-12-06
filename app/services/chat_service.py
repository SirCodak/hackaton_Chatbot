"""
ChatbotService — migrated from src/service.py.

Changes from original:
- Import of build_threaded_sql_agent updated to app.services.agent.agent
- Import of ErrorCode updated to app.core.constants
- Everything else (singleton pattern, all public methods) is identical
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import AsyncGenerator, Optional

from langchain.messages import HumanMessage

from app.core.constants import ErrorCode
from app.services.agent.agent import build_threaded_sql_agent


class ChatbotService:
    _instance: Optional["ChatbotService"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self.thread_manager = build_threaded_sql_agent()
        self._initialized = True

    # ── Thread management ─────────────────────────────────────────────────────

    async def create_thread(self, thread_name: Optional[str] = None) -> tuple[str, datetime]:
        thread_id = await asyncio.to_thread(self.thread_manager.create_thread, thread_name)
        return thread_id, datetime.utcnow()

    async def get_thread_id(self, thread_name: str) -> Optional[str]:
        return await asyncio.to_thread(self.thread_manager.get_thread_id, thread_name)

    async def list_threads(self) -> dict[str, str]:
        return await asyncio.to_thread(self.thread_manager.list_active_threads)

    async def resolve_thread_id(
        self,
        thread_id: Optional[str] = None,
        thread_name: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> str:
        if user_id:
            return await asyncio.to_thread(
                self.thread_manager.get_thread_id_for_user, user_id
            )
        if thread_id:
            return thread_id
        if thread_name:
            existing_id = await self.get_thread_id(thread_name)
            if existing_id:
                return existing_id
            new_thread_id, _ = await self.create_thread(thread_name)
            return new_thread_id
        new_thread_id, _ = await self.create_thread()
        return new_thread_id

    # ── Messaging ─────────────────────────────────────────────────────────────

    async def process_message(self, message: str, thread_id: str) -> str:
        return await asyncio.to_thread(
            self.thread_manager.process_message, message, thread_id
        )

    async def stream_message(
        self,
        message: str,
        thread_id: str,
    ) -> AsyncGenerator[str, None]:
        config = {"configurable": {"thread_id": thread_id}}
        try:
            agent_executor = self.thread_manager.agent_executor
            last_content = ""

            async for chunk in agent_executor.astream(
                {"messages": [HumanMessage(content=message)]},
                config=config,
                stream_mode="values",
            ):
                if "messages" in chunk and chunk["messages"]:
                    last_message = chunk["messages"][-1]
                    if hasattr(last_message, "content") and hasattr(last_message, "type"):
                        if last_message.type == "ai":
                            current_content = last_message.content
                            if current_content and current_content != last_content:
                                new_tokens = current_content[len(last_content):]
                                if new_tokens:
                                    yield new_tokens
                                last_content = current_content
        except Exception as e:
            raise RuntimeError(f"{ErrorCode.AGENT_ERROR}: {str(e)}") from e

    async def get_thread_history(self, thread_id: str) -> list:
        def _get_history():
            messages = self.thread_manager.get_thread_history(thread_id)
            serialized = []
            for msg in messages:
                if isinstance(msg, dict):
                    msg_type_val = msg.get("type", "human")
                    msg_content = msg.get("content", "")
                else:
                    msg_type_val = getattr(msg, "type", "human")
                    msg_content = getattr(msg, "content", "")

                msg_type = "human"
                if msg_type_val == "ai":
                    msg_type = "ai"
                elif msg_type_val == "system":
                    msg_type = "system"
                elif msg_type_val == "tool":
                    msg_type = "tool"

                if msg_type == "tool":
                    continue
                if msg_type == "ai" and not msg_content:
                    continue

                serialized.append({"type": msg_type, "content": msg_content})
            return serialized

        return await asyncio.to_thread(_get_history)


# ── Module-level singleton accessor (mirrors src/service.py) ─────────────────

_service_instance: Optional[ChatbotService] = None


def get_chatbot_service() -> ChatbotService:
    global _service_instance
    if _service_instance is None:
        _service_instance = ChatbotService()
    return _service_instance
