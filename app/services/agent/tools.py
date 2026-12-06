from __future__ import annotations

from langchain_community.tools import QuerySQLDatabaseTool
from langchain_community.utilities import SQLDatabase


def build_sql_tools(db: SQLDatabase) -> list:
    """
    Return the list of SQL tools available to the agent.

    Only the query execution tool is included — the toolkit's table-listing and
    query-checker tools are intentionally excluded to avoid extra LLM calls.
    """
    return [QuerySQLDatabaseTool(db=db)]
