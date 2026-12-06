"""
ThreadManager — migrated from sql_agent/thread_manager.py.

Changes from original:
- All imports updated to app.services.agent.* and app.core.*
- get_thread_id_for_user delegates to get_deterministic_thread_id from
  app/repositories/thread.py (same logic, now in the correct layer)
- Tool instantiation uses build_sql_tools() from app.services.agent.tools
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict, Optional

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage

from app.repositories.thread import get_deterministic_thread_id
from app.services.agent.checkpoint import create_azure_checkpoint_saver
from app.services.agent.db import build_sql_database
from app.services.agent.llm import build_llm
from app.services.agent.prompts import build_system_prompt
from app.services.agent.tools import build_sql_tools


class ThreadManager:
    def __init__(self):
        print("Using Azure SQL for persistent checkpointing")
        self.checkpointer = create_azure_checkpoint_saver()
        try:
            self.agent_executor = self._build_threaded_agent()
            print("Threaded agent executor initialized successfully")
        except Exception as e:
            print(f"Failed to initialize threaded agent executor: {e}")
            raise
        self.active_threads: Dict[str, str] = {}

    def _build_threaded_agent(self):
        model = build_llm()
        # No fallback: an agent without SQL tools hallucinates data instead of failing.
        db = build_sql_database()
        print(f"Connected to SQL database: {db._engine.url.database}")
        tools = build_sql_tools(db)
        print(f"SQL tools initialized with {len(tools)} tools (Only Query Tool)")
        system_prompt = build_system_prompt(dialect=db.dialect, schema_info=db.get_table_info())

        agent_executor = create_agent(
            model,
            tools,
            system_prompt=system_prompt,
            checkpointer=self.checkpointer,
        )
        return agent_executor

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
        try:
            result = self.agent_executor.invoke(
                {"messages": [HumanMessage(content=message)]},
                config=config,
            )
            if "messages" in result and result["messages"]:
                last_message = result["messages"][-1]
                if isinstance(last_message, AIMessage):
                    return last_message.content
                elif hasattr(last_message, "content"):
                    return last_message.content
            return str(result)
        except Exception as e:
            print(f"Error in process_message: {e}")
            import traceback
            traceback.print_exc()
            raise

    def get_thread_history(self, thread_id: str) -> list:
        config = {"configurable": {"thread_id": thread_id}}
        try:
            checkpoint_tuple = self.checkpointer.get_tuple(config)
            if checkpoint_tuple and checkpoint_tuple.checkpoint:
                channel_values = checkpoint_tuple.checkpoint["channel_values"]
                if "messages" in channel_values:
                    return channel_values["messages"]
        except Exception as e:
            print(f"Error retrieving thread history: {e}")
            import traceback
            traceback.print_exc()
        return []
