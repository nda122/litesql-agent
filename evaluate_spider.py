from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional

from src.database import format_schema_for_prompt, load_schema
from src.logger import TraceLogger, setup_logging
from src.models import ExecutionResult
from src.runner import run_agent

SPIDER_DIR = Path(__file__).resolve().parent / "spider_data" / "spider_data"
DATABASES_DIR = SPIDER_DIR / "database"


def _normalise(sql: str) -> str:
    sql = sql.strip().rstrip(";").strip()
    sql = re.sub(r"\s+", " ", sql)
    return sql.lower()


def _execute(sql: str, db_path: Path, timeout: float = 30.0) -> ExecutionResult:
    try:
        with sqlite3.connect(str(db_path), timeout=timeout) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            cursor = conn.execute(sql)
            data = cursor.fetchall()
            return ExecutionResult(success=True, data=data)
    except sqlite3.Error as exc:
        return ExecutionResult(success=False, error=f"{type(exc).__name__}: {exc}")


def _result_set_eq(a: Optional[list], b: Optional[list]) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if len(a) != len(b):
        return False
    return set(a) == set(b)


def evaluate_spider(max_questions: Optional[int] = None) -> None:
    log_dir = setup_logging()
    trace = TraceLogger(log_dir)

    fp = SPIDER_DIR / "dev.json"
    questions: list[dict] = json.loads(fp.read_text(encoding="utf-8"))

    logging.info("[spider] loaded %d questions from dev.json", len(questions))

    if max_questions:
        questions = questions[:max_questions]

    total = len(questions)
    exe_ok = 0
    em_ok = 0
    agent_failures = 0
    details: list[dict] = []

    print(f"\n{'='*70}")
    print(f"  Spider Dev Set Evaluation  —  {total} question(s)")
    print(f"{'='*70}\n")

    for idx, item in enumerate(questions, 1):
        db_id = item["db_id"]
        question = item["question"]
        gold_sql = item["query"].strip()

        db_file = DATABASES_DIR / db_id / f"{db_id}.sqlite"
        if not db_file.exists():
            logging.warning("[spider] db not found: %s", db_file)
            print(f"  [{idx}/{total}] DB missing: {db_id}")
            continue

        print(f"  [{idx}/{total}] (db={db_id}) {question[:90]}")
        logging.info("[spider] db=%s question=%.80s", db_id, question)

        try:
            schema_dict = load_schema(db_file)
            schema_text = format_schema_for_prompt(schema_dict)
        except Exception as exc:
            logging.warning("[spider] schema load failed for %s: %s", db_id, exc)
            print(f"           schema load failed: {exc}")
            continue

        trace.begin_run(question, schema_text, gold_sql=gold_sql)

        t0 = time.time()
        try:
            state = run_agent(question, schema_text, db_path=str(db_file))
        except Exception as exc:
            logging.exception("[spider] agent failed for db=%s", db_id)
            print(f"           AGENT EXCEPTION: {exc}")
            agent_failures += 1
            trace.log_full_state(
                {"candidates": [], "candidate_groups": [], "sql": None, "execution_result": None},
                sql_match=False, exe_match=False,
            )
            continue

        elapsed = time.time() - t0
        gen_sql = (state.get("sql") or "").strip()

        em = _normalise(gen_sql) == _normalise(gold_sql)
        if em:
            em_ok += 1

        gold_res = _execute(gold_sql, db_file)
        if gen_sql:
            gen_res = _execute(gen_sql, db_file)
        else:
            gen_res = ExecutionResult(success=False, error="no SQL generated")

        exe = (
            gold_res.success
            and gen_res.success
            and _result_set_eq(gold_res.data, gen_res.data)
        )
        if exe:
            exe_ok += 1

        trace.log_full_state(state, sql_match=em, exe_match=exe)

        em_label = "EM_OK" if em else "MISMATCH"
        exe_label = "EXE_OK" if exe else "FAIL"
        print(f"           EM={em_label:>8}  EXE={exe_label:>7}  ({elapsed:.1f}s)  sql_len={len(gen_sql)}")

        if not em or not exe:
            details.append({
                "db_id": db_id,
                "question": question,
                "gold_sql": gold_sql,
                "generated_sql": gen_sql,
                "em": em,
                "exe": exe,
                "gold_error": gold_res.error if not gold_res.success else None,
                "gen_error": gen_res.error if not gen_res.success else None,
            })

    print(f"\n{'='*70}")
    print(f"  Summary  ({total} questions)")
    print(f"{'='*70}")
    print(f"  Execution Accuracy (EXE)  :  {exe_ok:>4} / {total:>4}  ({exe_ok/total:.2%})")
    print(f"  Exact Match      (EM)     :  {em_ok:>4} / {total:>4}  ({em_ok/total:.2%})")
    print(f"  Agent failures            :  {agent_failures:>4}")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Spider Dev Set Evaluation")
    parser.add_argument("--max-questions", "-n", type=int, default=None)
    args = parser.parse_args()

    evaluate_spider(max_questions=args.max_questions)
