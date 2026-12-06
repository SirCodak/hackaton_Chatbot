import os
from typing import Optional

from langsmith import Client

from app.core.config import settings


def setup_langsmith() -> Optional[Client]:
    if not settings.LANGSMITH_TRACING:
        return None

    if not settings.LANGSMITH_API_KEY:
        print("Warning: LANGSMITH_TRACING is enabled but LANGSMITH_API_KEY is not set")
        return None

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.LANGSMITH_API_KEY
    os.environ["LANGSMITH_PROJECT"] = settings.LANGSMITH_PROJECT
    os.environ["LANGSMITH_ENDPOINT"] = settings.LANGSMITH_ENDPOINT

    try:
        client = Client(
            api_key=settings.LANGSMITH_API_KEY,
            api_url=settings.LANGSMITH_ENDPOINT,
        )
        print(f"LangSmith tracing enabled for project: {settings.LANGSMITH_PROJECT}")
        return client
    except Exception as e:
        print(f"Failed to initialize LangSmith client: {e}")
        return None


def get_langsmith_project_name() -> str:
    return settings.LANGSMITH_PROJECT
