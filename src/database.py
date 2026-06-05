from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path
from typing import Union

from src.models import ExecutionResult

_VALID_START = re.compile(
    r"^\s*(SELECT|WITH|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|EXPLAIN|PRAGMA)\b",
    re.IGNORECASE,
)
_MULTI_STMT = re.compile(
    r";\s*(?:SELECT|WITH|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER)\b",
    re.IGNORECASE | re.DOTALL,
)


def sanitize_sql(sql: str) -> str:
    if not sql or not sql.strip():
        raise ValueError("sanitize_sql: received empty SQL string.")
    sql = sql.strip()
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", "", sql)
    sql = re.sub(r"[ \t\r\n]+", " ", sql).strip()
    sql = sql.rstrip(";").strip() + ";"
    if not _VALID_START.match(sql):
        raise ValueError(
            f"sanitize_sql: not a recognised SQL statement.\n"
            f"First 120 chars: {sql[:120]!r}"
        )
    if _MULTI_STMT.search(sql):
        logging.warning(
            "[sanitize_sql] Multiple statements detected — only the first will run."
        )
    return sql


def execute_sql(
    sql: str,
    db_path: Union[str, Path],
    timeout: float = 30.0,
) -> ExecutionResult:
    try:
        sql = sanitize_sql(sql)
    except ValueError as ve:
        logging.warning("[execute_sql] sanitise failed: %s", ve)
        return ExecutionResult(success=False, error=str(ve))

    try:
        with sqlite3.connect(str(db_path), timeout=timeout) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            cursor = conn.cursor()
            cursor.execute(sql)
            data = cursor.fetchall()
            return ExecutionResult(success=True, data=data)
    except sqlite3.OperationalError as exc:
        msg = f"OperationalError: {exc}  |  SQL[:200]: {sql[:200]!r}"
        logging.warning("[execute_sql] %s", msg)
        return ExecutionResult(success=False, error=msg)
    except sqlite3.Error as exc:
        msg = f"{type(exc).__name__}: {exc}  |  SQL[:200]: {sql[:200]!r}"
        logging.warning("[execute_sql] %s", msg)
        return ExecutionResult(success=False, error=msg)


def load_schema(db_path: Union[str, Path]) -> dict:
    schema: dict = {}
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        tables = [r[0] for r in cur.fetchall()]
        for table in tables:
            schema[table] = {}
            safe_name = table.replace('"', '""')
            cur.execute(f'PRAGMA table_info("{safe_name}");')
            for col in cur.fetchall():
                schema[table][col[1]] = {
                    "type": col[2],
                    "nullable": not col[3],
                    "default": col[4],
                    "pk": col[5],
                }
    return schema


def format_schema_for_prompt(schema: dict) -> str:
    lines: list[str] = []
    for table, columns in schema.items():
        lines.append(f"TABLE {table}")
        for col_name, meta in columns.items():
            parts = [f"  {col_name:<20} {meta['type']:<12}"]
            parts.append("NULLABLE  " if meta["nullable"] else "NOT NULL  ")
            if meta["pk"]:
                parts.append("PRIMARY KEY")
            if meta["default"] is not None:
                parts.append(f"DEFAULT {meta['default']}")
            lines.append("".join(parts).rstrip())
        lines.append("")
    return "\n".join(lines).strip()


def read_schema(path: Union[str, Path]) -> str:
    return Path(path).read_text(encoding="utf-8")
