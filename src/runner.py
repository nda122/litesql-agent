from __future__ import annotations

import logging

from src.graph import sql_agent


def run_agent(question: str, schema_text: str, db_path: str = "") -> dict:
    langfuse_handler = None
    try:
        from langfuse.langchain import CallbackHandler
        langfuse_handler = CallbackHandler()
    except ImportError:
        pass

    initial_state: dict = {
        "question": question,
        "schema": schema_text,
        "db_path": db_path,
    }

    logging.info("[run_agent] starting  question=%s", question[:80])
    config = {"callbacks": [langfuse_handler]} if langfuse_handler else {}
    result = sql_agent.invoke(initial_state, config=config)

    sql = result.get("sql") or ""
    exec_res = result.get("execution_result")
    success = bool(exec_res and exec_res.success)
    logging.info("[run_agent] done  sql_len=%d  success=%s", len(sql), success)

    return result
