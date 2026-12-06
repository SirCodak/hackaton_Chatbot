"""
ChatbotService — HACKATON (copia de chat_service.py): usa el ThreadManager de Payku.

Changes from original:
- Import of build_threaded_sql_agent updated to app.services.agent.agent
- Import of ErrorCode updated to app.core.constants
- Everything else (singleton pattern, all public methods) is identical
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, Optional

from langchain.messages import AIMessage, HumanMessage, ToolMessage

from app.core.constants import ErrorCode
from app.services.agent import sdpay_HACKATON as sdpay
from app.services.agent.thread_manager_HACKATON import DURABILITY, ThreadManager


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
        self.thread_manager = ThreadManager()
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
    ) -> AsyncGenerator[dict, None]:
        """Emite {"type": "tool", "content": <nombre>} cuando el agente llama una tool y
        {"type": "token", "content": <texto>} a medida que el LLM escribe.

        stream_mode="messages" entrega los tokens del LLM en vivo; el original usaba "values",
        que solo entrega el mensaje completo al terminar cada paso (por eso no se veía el streaming).
        """
        config = {"configurable": {"thread_id": thread_id}}
        try:
            async for msg, meta in self.thread_manager.agent_executor.astream(
                {"messages": [HumanMessage(content=message)]},
                config=config,
                stream_mode="messages",
                durability=DURABILITY,
            ):
                if isinstance(msg, ToolMessage) and msg.name in sdpay.TOOLS_COBRO:
                    try:  # cobro de SD Pay que queda por confirmar en la app: va al front como tarjeta
                        card = sdpay.tarjeta_cobro(json.loads(msg.content))
                    except (TypeError, ValueError):
                        card = None
                    if card:
                        yield {"type": "cobro", "cobro": card}
                    continue
                if isinstance(msg, ToolMessage) and msg.name == "proponer_cobro":
                    try:  # la tool devolvió {"card": {...}} (o {"error"}): la tarjeta va al front como evento propio
                        card = json.loads(msg.content).get("card")
                    except (TypeError, ValueError):
                        card = None
                    if card:
                        yield {"type": "card", "card": card}
                    continue
                if meta.get("langgraph_node") != "model" or not isinstance(msg, AIMessage):
                    continue  # ToolMessages y otros nodos no van al usuario
                for tc in getattr(msg, "tool_call_chunks", None) or msg.tool_calls:
                    if tc.get("name"):
                        yield {"type": "tool", "content": tc["name"]}
                if msg.text:  # Gemini: content puede ser lista de partes
                    yield {"type": "token", "content": msg.text}
        except Exception as e:
            raise RuntimeError(f"{ErrorCode.AGENT_ERROR}: {str(e)}") from e

    async def nota_al_agente(self, thread_id: str, texto: str) -> None:
        """Deja una nota en el hilo para que el agente sepa qué pasó con una tarjeta (confirmada, rechazada)."""
        if not thread_id:
            return
        try:
            await asyncio.to_thread(
                self.thread_manager.agent_executor.update_state,
                {"configurable": {"thread_id": thread_id}},
                {"messages": [AIMessage(content=f"[sistema] {texto}")]},
                as_node="model",
            )
        except Exception as e:  # best-effort: la tarjeta ya quedó resuelta aunque el hilo no se entere
            print(f"No se pudo avisar al agente: {e}")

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
                    msg_content = getattr(msg, "text", None) or getattr(msg, "content", "")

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
