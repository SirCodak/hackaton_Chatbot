from app.services.agent.langsmith_config import setup_langsmith
from app.services.agent.thread_manager import ThreadManager


def build_threaded_sql_agent() -> ThreadManager:
    setup_langsmith()
    return ThreadManager()
