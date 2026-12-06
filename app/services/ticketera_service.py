"""
Demo ticketera: mismo chatbot que /chat/*, apuntando a DEMO_TICKETERA.Consolidado_Tickets.

Solo cambia la vista, el prompt y el prefijo del thread; todo lo demás se hereda.
"""
from __future__ import annotations

import threading

from langchain.agents import create_agent
from langchain_community.utilities import SQLDatabase

from app.core.config import settings
from app.repositories.thread import get_deterministic_thread_id
from app.services.agent.llm import build_llm
from app.services.agent.prompts import build_ticketera_prompt
from app.services.agent.thread_manager import ThreadManager
from app.services.agent.tools import build_sql_tools
from app.services.chat_service import ChatbotService

SCHEMA = "DEMO_TICKETERA"
VIEW = "Consolidado_Tickets"
THREAD_PREFIX = "ticketera:"  # evita compartir historial con /chat/* para el mismo user_id


class TicketeraThreadManager(ThreadManager):
    def _build_threaded_agent(self):
        db = SQLDatabase.from_uri(
            settings.build_azure_sql_url(),
            engine_args={"pool_pre_ping": True},
            schema=SCHEMA,
            include_tables=[VIEW],
            view_support=True,
        )
        return create_agent(
            build_llm(),
            build_sql_tools(db),
            system_prompt=build_ticketera_prompt(dialect=db.dialect, schema_info=db.get_table_info()),
            checkpointer=self.checkpointer,
        )

    def get_thread_id_for_user(self, user_id: str) -> str:
        return get_deterministic_thread_id(THREAD_PREFIX + user_id)


class TicketeraChatbotService(ChatbotService):
    _instance = None  # slot propio: heredar el de ChatbotService devolvería el bot de incidencias

    def __init__(self):
        if self._initialized:
            return
        self.thread_manager = TicketeraThreadManager()
        self._initialized = True


_lock = threading.Lock()


def get_ticketera_service() -> TicketeraChatbotService:
    # Si la construcción falla, _initialized queda en False y la próxima llamada reintenta.
    with _lock:
        return TicketeraChatbotService()
