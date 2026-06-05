from __future__ import annotations

import json
import logging

from src.config import DB_PATH, QUESTIONS_PATH, SCHEMA_PATH
from src.database import read_schema
from src.logger import TraceLogger, setup_logging
from src.runner import run_agent


def evaluate() -> None:
    log_dir = setup_logging()
    trace = TraceLogger(log_dir)

    schema_text = read_schema(SCHEMA_PATH)
    logging.info("[evaluate] schema loaded from %s", SCHEMA_PATH)

    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        questions_data: list[dict] = json.load(f)

    total = len(questions_data)
    correct_sql = 0
    exec_ok = 0
    failures: list[dict] = []

    print(f"\n{'─'*60}")
    print(f"  Evaluation — {total} question(s)")
    print(f"{'─'*60}\n")

    for i, item in enumerate(questions_data, 1):
        question = item["english_question"]
        gold_sql = item.get("sql_answer", "").strip()

        print(f"[{i}/{total}] {question}")
        logging.info("[evaluate] question %d/%d: %s", i, total, question[:80])

        trace.begin_run(question, schema_text, gold_sql=gold_sql)

        try:
            state = run_agent(question, schema_text, db_path=str(DB_PATH))
            gen_sql = (state.get("sql") or "").strip()
            exec_res = state.get("execution_result")

            sql_match = gen_sql == gold_sql
            exec_success = exec_res and exec_res.success

            trace.log_full_state(state, sql_match=sql_match)

            if sql_match:
                correct_sql += 1
            if exec_success:
                exec_ok += 1

            sql_icon = "OK" if sql_match else "MISMATCH"
            exec_icon = "OK" if exec_success else "FAIL"
            print(f"  Generated : {gen_sql}")
            print(f"  Gold      : {gold_sql}")
            print(f"  SQL Match : {sql_icon:>8}   Execution : {exec_icon}")

            if not exec_success:
                err = exec_res.error if exec_res else "no execution result"
                print(f"  Error     : {err}")
                failures.append({
                    "question": question,
                    "gold_sql": gold_sql,
                    "generated_sql": gen_sql,
                    "error": err,
                })

        except Exception as exc:
            logging.exception("[evaluate] agent failed for: %s", question)
            print(f"  AGENT EXCEPTION: {exc}")
            trace.log_full_state(
                {"candidates": [], "candidate_groups": [], "sql": None, "execution_result": None},
                sql_match=False,
            )
            failures.append({
                "question": question,
                "gold_sql": gold_sql,
                "generated_sql": "<agent failed>",
                "error": str(exc),
            })

        print()

    print(f"{'─'*60}")
    print(f"  Total questions  : {total}")
    print(f"  SQL matches      : {correct_sql:>3}  ({correct_sql/total:.1%})")
    print(f"  Exec successes   : {exec_ok:>3}  ({exec_ok/total:.1%})")
    print(f"{'─'*60}\n")

    if failures:
        print("  Failure details:")
        for f in failures:
            print(f"  - {f['question']}")
            print(f"      gold : {f['gold_sql'][:100]}")
            print(f"      gen  : {f['generated_sql'][:100]}")
            print(f"      err  : {f['error']}\n")


if __name__ == "__main__":
    evaluate()
