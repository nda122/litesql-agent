from __future__ import annotations

import logging

from src.config import GENERATION_MODEL, NUM_SAMPLES, REVISION_MODEL
from src.database import execute_sql
from src.llm import call_llm
from src.parsers import clean_csc_output
from src.state import AgentState


def sample_candidates_node(state: AgentState) -> dict:
    question = state["question"]
    schema = state["schema"]
    n = NUM_SAMPLES
    logging.info("[sample_candidates] generating %d candidates (model=%s)", n, GENERATION_MODEL)

    prompt = (
        "You first thinks about the reasoning process in the mind and then "
        "provides the user with the answer.\n\n"
        "Task Overview:\n"
        "You are a data science expert. Below, you are provided with a database "
        "schema and a natural language question. Your task is to understand the "
        "schema and generate a valid SQL query to answer the question.\n\n"
        "Database Engine:\n"
        "SQLite\n\n"
        "Database Schema:\n"
        f"{schema}\n\n"
        "This schema describes the database's structure, including tables, "
        "columns, primary keys, foreign keys, and any relevant relationships "
        "or constraints.\n\n"
        "Question:\n"
        f"{question}\n\n"
        "Instructions:\n"
        "- Make sure you only output the information that is asked in the "
        "question. If the question asks for a specific column, make sure to "
        "only include that column in the SELECT clause, nothing more.\n"
        "- The generated query should return all of the information asked in "
        "the question without any missing or extra information.\n"
        "- Before generating the final SQL query, please think through the "
        "steps of how to write the query.\n\n"
        "Output Format:\n"
        "Show your work in <think> </think> tags. And return the final SQLite "
        "SQL query that starts with keyword SELECT in <answer> </answer> tags, "
        "for example <answer>SELECT AVG(rating_score) FROM movies</answer>."
    )

    candidates: list[str] = []
    for i in range(n):
        response = call_llm(
            prompt=prompt,
            temperature=0.5,
            model=GENERATION_MODEL,
        )
        sql = clean_csc_output(response)
        candidates.append(sql)
        logging.info("[sample_candidates] candidate #%d  sql_len=%d", i + 1, len(sql))

    return {"candidates": candidates}


def cluster_and_vote_node(state: AgentState) -> dict:
    candidates = state.get("candidates", [])
    logging.info("[cluster_and_vote] executing %d candidates", len(candidates))

    execution_groups: dict[str, dict] = {}
    db_path = state.get("db_path", "")

    for query in candidates:
        exec_res = execute_sql(query, db_path)
        group_key = (
            f"ERROR: {exec_res.error}"
            if not exec_res.success
            else f"DATA: {exec_res.data}"
        )
        if group_key not in execution_groups:
            execution_groups[group_key] = {
                "query_sample": query,
                "count": 0,
                "status": "success" if exec_res.success else "error",
                "error": exec_res.error,
            }
        execution_groups[group_key]["count"] += 1

    sorted_groups = sorted(
        execution_groups.values(),
        key=lambda x: x["count"],
        reverse=True,
    )

    for g in sorted_groups:
        logging.info(
            "[cluster_and_vote] group  status=%s  count=%d  sql_len=%d",
            g["status"], g["count"], len(g["query_sample"]),
        )

    top = sorted_groups[0]
    top_res = execute_sql(top["query_sample"], db_path)

    return {
        "candidate_groups": sorted_groups,
        "sql": top["query_sample"],
        "execution_result": top_res,
    }


def merge_revision_node(state: AgentState) -> dict:
    groups = state.get("candidate_groups", [])
    question = state["question"]
    schema = state["schema"]
    logging.info("[merge_revision] resolving %d groups (model=%s)", len(groups), REVISION_MODEL)

    cand_a = groups[0]["query_sample"]
    status_a = (
        "Executed successfully"
        if groups[0]["status"] == "success"
        else f"Database Error: {groups[0]['error']}"
    )

    if len(groups) > 1:
        cand_b = groups[1]["query_sample"]
        status_b = (
            "Executed successfully"
            if groups[1]["status"] == "success"
            else f"Database Error: {groups[1]['error']}"
        )
    else:
        cand_b = "None generated"
        status_b = "N/A"

    prompt = (
        "You first thinks about the reasoning process in the mind and then "
        "provides the user with the answer.\n\n"
        "Task Overview:\n"
        "You are a data science expert. Below, you are provided with a database "
        "schema, a natural language question, some draft SQL and its "
        "corresponding execution result. Your task is to understand the schema "
        "and generate a valid SQL query to answer the question.\n\n"
        "Database Engine:\n"
        "SQLite\n\n"
        "Database Schema:\n"
        f"{schema}\n\n"
        "This schema describes the database's structure, including tables, "
        "columns, primary keys, foreign keys, and any relevant relationships "
        "or constraints.\n\n"
        "Question:\n"
        f"{question}\n\n"
        "Here are some corresponding draft SQL and execute result:\n"
        f"1. {cand_a}\n"
        f"Execution result\n"
        f"{status_a}\n"
        f"2. {cand_b}\n"
        f"Execution result\n"
        f"{status_b}\n\n"
        "Instructions:\n"
        "- You should first carefully analyze each draft SQL, compare their "
        "differences, and then conduct further analysis based on user questions "
        "to determine which draft SQL is correct in the end.\n"
        "- Remember that one of the draft SQLs is correct. You do not need to "
        "generate a new SQL combining their characteristics. Instead, output "
        "the draft SQL that you think is correct after careful analysis.\n"
        "- Before generating the final SQL query, please think through the "
        "steps of how to write the query.\n\n"
        "Output Format:\n"
        "Show your work in <think> </think> tags. And return the final SQLite "
        "SQL query that starts with keyword 'SELECT' in <answer> </answer> "
        "tags, for example <answer>SELECT AVG(rating_score) FROM movies</answer>."
    )

    response = call_llm(
        prompt=prompt,
        temperature=0.0,
        model=REVISION_MODEL,
    )
    final_sql = clean_csc_output(response)
    logging.info("[merge_revision] final_sql_len=%d", len(final_sql))

    exec_result = execute_sql(final_sql, state.get("db_path", ""))
    return {"sql": final_sql, "execution_result": exec_result}
