"""
ThreadManager — HACKATON (copia de thread_manager.py).

Cambios vs original:
- Tools: API de Payku (payku_HACKATON.TOOLS) en vez de SQL.
- Prompt dinámico con la fecha de hoy (prompts_HACKATON) vía middleware.
- LLM: llm_HACKATON (Gemini si hay GEMINI_API_KEY). Se usa `.text` porque Gemini 3 devuelve el
  contenido como lista de partes, no como string.
- Checkpoints: PostgresSaver en Supabase (variables AZURE_SQL_*), con fallback a memoria.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import Dict, Optional

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver

from app.core.config_HACKATON import settings
from app.repositories.thread import get_deterministic_thread_id
from app.services.agent.llm_HACKATON import build_llm
from app.services.acciones_HACKATON import proponer_cobro
from app.services.agent.payku_HACKATON import TOOLS as PAYKU_TOOLS, hoy, warmup as payku_warmup
from app.services.agent.prompts_HACKATON import build_payku_prompt
from app.services.agent.sdpay_HACKATON import FUNCIONES_AGENTE as SDPAY_FUNCIONES


# Cobros: el agente solo propone (tarjeta); crear_link_cobro queda fuera de sus tools.
TOOLS = [t for t in PAYKU_TOOLS if t.name != "crear_link_cobro"] + [tool(proponer_cobro)] + [tool(f) for f in SDPAY_FUNCIONES]


class _PostgresSaver(PostgresSaver):
    """PostgresSaver sync no implementa los métodos async; /chat/stream usa astream → se delegan a un thread."""

    async def aget_tuple(self, config):
        return await asyncio.to_thread(self.get_tuple, config)

    async def aput(self, config, checkpoint, metadata, new_versions):
        return await asyncio.to_thread(self.put, config, checkpoint, metadata, new_versions)

    async def aput_writes(self, config, writes, task_id, task_path=""):
        return await asyncio.to_thread(self.put_writes, config, writes, task_id, task_path)

    async def alist(self, config, *, filter=None, before=None, limit=None):
        items = await asyncio.to_thread(lambda: list(self.list(config, filter=filter, before=before, limit=limit)))
        for item in items:
            yield item


def build_checkpointer():
    url = settings.build_postgres_url()
    if url:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = None
        try:
            pool = ConnectionPool(
                url,
                min_size=2,
                max_size=5,
                timeout=10,
                # Sin `check` por checkout: costaba un viaje extra (~150 ms) a Supabase en cada operación.
                # ponytail: se recicla por tiempo; si la red corta una conexión antes, falla 1 request y el pool la descarta.
                max_idle=120,
                max_lifetime=900,
                kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
            )
            saver = _PostgresSaver(pool)
            saver.setup()  # crea sus tablas si no existen
            print("Checkpoints en Supabase (Postgres)")
            return saver
        except Exception as e:
            if pool:
                pool.close()
            print(f"Supabase no disponible ({e}); checkpoints en memoria")
    else:
        print("Sin AZURE_SQL_* configurado; checkpoints en memoria")
    return InMemorySaver()


@dynamic_prompt
def _prompt_con_fecha(request: ModelRequest) -> str:
    return build_payku_prompt(hoy())


# Guardar el checkpoint una sola vez al final del turno, no en cada paso del grafo
# (eran ~10 escrituras a Supabase por turno). Si el proceso muere a mitad de un turno, ese turno se pierde.
DURABILITY = "exit"


class ThreadManager:
    def __init__(self):
        self.checkpointer = build_checkpointer()
        self.llm = build_llm()
        self.agent_executor = create_agent(
            self.llm,
            TOOLS,
            middleware=[_prompt_con_fecha],
            checkpointer=self.checkpointer,
        )
        print(f"Agente Payku listo con {len(TOOLS)} tools")
        self.active_threads: Dict[str, str] = {}

    def warmup(self) -> None:
        """Abre las conexiones (Gemini, Payku) antes del primer usuario, para que su primera respuesta no pague el arranque."""
        try:
            self.llm.invoke("ok")
            payku_warmup()
        except Exception as e:
            print(f"Warmup falló (no bloquea): {e}")

    # ── Thread management ─────────────────────────────────────────────────────

    def create_thread(self, thread_name: Optional[str] = None) -> str:
        thread_id = str(uuid.uuid4())
        if thread_name:
            self.active_threads[thread_name] = thread_id
        return thread_id

    def get_thread_id_for_user(self, user_id: str) -> str:
        return get_deterministic_thread_id(user_id)

    def get_thread_id(self, thread_name: str) -> Optional[str]:
        return self.active_threads.get(thread_name)

    def list_active_threads(self) -> Dict[str, str]:
        return self.active_threads.copy()

    # ── Message processing ────────────────────────────────────────────────────

    def process_message(self, message: str, thread_id: str) -> str:
        config = {"configurable": {"thread_id": thread_id}}
        result = self.agent_executor.invoke(
            {"messages": [HumanMessage(content=message)]},
            config=config,
            durability=DURABILITY,
        )
        if "messages" in result and result["messages"]:
            last_message = result["messages"][-1]
            if isinstance(last_message, AIMessage):
                return last_message.text
        return str(result)

    def get_thread_history(self, thread_id: str) -> list:
        config = {"configurable": {"thread_id": thread_id}}
        try:
            checkpoint_tuple = self.checkpointer.get_tuple(config)
            if checkpoint_tuple and checkpoint_tuple.checkpoint:
                return checkpoint_tuple.checkpoint["channel_values"].get("messages", [])
        except Exception as e:
            print(f"Error retrieving thread history: {e}")
        return []
