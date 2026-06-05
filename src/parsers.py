from __future__ import annotations

import logging
import re


def _clean_sql_candidate(sql: str) -> str:
    sql = re.sub(r"\*{1,2}|_{1,2}", "", sql)
    sql = re.sub(r"`+", "", sql)
    sql = re.sub(r"\n{3,}", "\n\n", sql)
    return sql.strip()


def _extract_sql(llm_response: str) -> str:
    text = llm_response.strip()
    match = re.search(
        r"```(?:sql|sqlite|SQL|Sql)?\s*\n?(.*?)(?:\n?```|$)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    if match:
        candidate = match.group(1).strip()
        if candidate:
            return _clean_sql_candidate(candidate)
    match = re.search(
        r"(?i)\b(SELECT|WITH|INSERT|UPDATE|DELETE|CREATE)\b.*",
        text,
        re.DOTALL,
    )
    if match:
        sql_part = match.group(0).strip()
        if ";" in sql_part:
            sql_part = sql_part[: sql_part.rfind(";") + 1]
        if sql_part:
            return _clean_sql_candidate(sql_part)
    logging.warning("[_extract_sql] could not extract SQL: %s", text[:200])
    return ""


def clean_csc_output(text: str) -> str:
    match = re.search(r"<answer>(.*?)</answer>", text, re.DOTALL)
    if match:
        return match.group(1).strip().replace("```sql", "").replace("```", "")
    return text.strip()
