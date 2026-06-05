from __future__ import annotations

import html
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any


class _LevelFilter(logging.Filter):
    def __init__(self, level: int) -> None:
        self.level = level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno == self.level


def setup_logging(log_root: Path | None = None) -> Path:
    if log_root is None:
        log_root = Path(__file__).resolve().parent.parent / "logs"

    session_dir = log_root / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    session_dir.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    if root.handlers:
        root.handlers.clear()
    root.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s")

    for filename, level in [
        ("debug.log", logging.DEBUG),
        ("info.log", logging.INFO),
        ("warning.log", logging.WARNING),
    ]:
        fh = logging.FileHandler(session_dir / filename, encoding="utf-8")
        fh.setLevel(level)
        fh.addFilter(_LevelFilter(level))
        fh.setFormatter(fmt)
        root.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    root.addHandler(ch)

    return session_dir


class TraceLogger:
    def __init__(self, log_dir: Path) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.json_path = self.log_dir / "traces.json"
        self.html_path = self.log_dir / "traces.html"
        self._current: dict[str, Any] | None = None
        self._run_index: int = 0

    def begin_run(
        self,
        question: str,
        schema: str,
        gold_sql: str | None = None,
    ) -> None:
        self._run_index += 1
        self._current = {
            "run": self._run_index,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "question": question,
            "schema": schema,
            "gold_sql": gold_sql,
            "candidates": [],
            "candidate_groups": [],
            "routed_to_merge": None,
            "sql": None,
            "execution_result": None,
            "sql_match": None,
            "exe_match": None,
        }

    def log_full_state(
        self,
        state: dict[str, Any],
        sql_match: bool | None = None,
        exe_match: bool | None = None,
    ) -> None:
        if self._current is None:
            return
        self._current["candidates"] = state.get("candidates", [])
        groups = state.get("candidate_groups", [])
        self._current["candidate_groups"] = groups
        if groups:
            top = groups[0]
            self._current["routed_to_merge"] = not (
                top["status"] == "success" and top["count"] >= 3
            )
        self._current["sql"] = state.get("sql")
        er = state.get("execution_result")
        if er is not None:
            self._current["execution_result"] = {
                "success": er.success,
                "data": er.data,
                "error": er.error,
            }
        if sql_match is not None:
            self._current["sql_match"] = sql_match
        if exe_match is not None:
            self._current["exe_match"] = exe_match
        self._flush()
        self._current = None

    def _flush(self) -> None:
        if self._current is None:
            return
        runs: list[dict] = []
        if self.json_path.exists():
            try:
                runs = json.loads(self.json_path.read_text(encoding="utf-8"))
            except Exception:
                runs = []
        runs.append(self._current)
        self.json_path.write_text(
            json.dumps(runs, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )
        self._generate_html(runs)

    def _generate_html(self, runs: list[dict]) -> None:
        html_content = self._build_html(runs)
        self.html_path.write_text(html_content, encoding="utf-8")

    @staticmethod
    def _build_html(runs: list[dict]) -> str:
        total = len(runs)
        matches = sum(1 for r in runs if r.get("sql_match"))
        mismatches = total - matches
        exe_ok_count = sum(
            1 for r in runs if (r.get("execution_result") or {}).get("success")
        )
        exe_fail_count = total - exe_ok_count
        cards_html = "\n".join(
            TraceLogger._render_run_card(r) for r in reversed(runs)
        )
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Text-to-SQL — Agent Trace Report</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: #f4f5f7; color: #1a1a2e; line-height: 1.6; padding: 2rem 1.5rem;
  }}
  .container {{ max-width: 1100px; margin: 0 auto; }}
  header {{ margin-bottom: 2rem; }}
  header h1 {{ font-size: 1.65rem; font-weight: 700; color: #0f172a; }}
  header .subtitle {{ color: #475569; font-size: 0.9rem; margin-top: 0.25rem; }}
  .summary {{
    display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 2rem;
  }}
  .stat-card {{
    flex: 1; min-width: 140px; background: #fff; border-radius: 10px;
    padding: 1rem 1.25rem; box-shadow: 0 1px 3px rgba(0,0,0,.08);
  }}
  .stat-card .label {{ font-size: 0.75rem; text-transform: uppercase;
    letter-spacing: .04em; color: #64748b; }}
  .stat-card .value {{ font-size: 1.5rem; font-weight: 700; margin-top: 2px; }}
  .stat-card .value.green {{ color: #16a34a; }}
  .stat-card .value.red {{ color: #dc2626; }}
  .stat-card .value.blue {{ color: #2563eb; }}
  .card {{
    background: #fff; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,.07);
    margin-bottom: 1.5rem; overflow: hidden; border-left: 4px solid #cbd5e1;
  }}
  .card.match {{ border-left-color: #16a34a; }}
  .card.mismatch {{ border-left-color: #dc2626; }}
  .card-header {{
    display: flex; align-items: center; gap: 0.75rem;
    padding: 0.85rem 1.25rem; background: #f8fafc; border-bottom: 1px solid #e2e8f0;
  }}
  .card-header .badge {{
    display: inline-block; font-size: 0.7rem; font-weight: 600;
    padding: 2px 10px; border-radius: 999px; text-transform: uppercase;
  }}
  .badge.match {{ background: #dcfce7; color: #166534; }}
  .badge.mismatch {{ background: #fee2e2; color: #991b1b; }}
  .badge.success {{ background: #dcfce7; color: #166534; }}
  .badge.fail {{ background: #fee2e2; color: #991b1b; }}
  .badge.merge {{ background: #fef3c7; color: #92400e; }}
  .badge.end {{ background: #e0e7ff; color: #3730a3; }}
  .card-header h2 {{ font-size: 0.95rem; font-weight: 600; flex: 1; }}
  .card-header .time {{ font-size: 0.8rem; color: #94a3b8; }}
  .card-body {{ padding: 1rem 1.25rem 1.25rem; }}
  .field {{ margin-bottom: 0.9rem; }}
  .field:last-child {{ margin-bottom: 0; }}
  .field label {{
    display: block; font-size: 0.72rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: .05em; color: #64748b; margin-bottom: 0.3rem;
  }}
  .field .value {{ font-size: 0.92rem; color: #1e293b; }}
  pre.sql, pre.code {{
    background: #0f172a; color: #e2e8f0; border-radius: 8px; padding: 0.85rem 1rem;
    font-family: "JetBrains Mono", "Fira Code", "Cascadia Code", Consolas, monospace;
    font-size: 0.82rem; line-height: 1.5; overflow-x: auto; white-space: pre-wrap;
    word-break: break-word; margin-top: 4px;
  }}
  pre.code {{ background: #1e293b; }}
  details {{ margin-top: 0.6rem; }}
  details summary {{
    cursor: pointer; font-size: 0.82rem; font-weight: 600; color: #475569;
    padding: 0.3rem 0;
  }}
  details summary:hover {{ color: #1e293b; }}
  table {{
    width: 100%; border-collapse: collapse; font-size: 0.82rem;
    margin-top: 0.4rem;
  }}
  th, td {{ text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid #e2e8f0; }}
  th {{ background: #f1f5f9; font-weight: 600; color: #475569; font-size: 0.72rem;
    text-transform: uppercase; letter-spacing: .04em; }}
  tr:hover {{ background: #f8fafc; }}
  td.sql-cell {{ max-width: 400px; overflow-x: auto; }}
  td.sql-cell pre {{ background: transparent; padding: 0; margin: 0; font-size: 0.78rem; }}
  .exec-data {{
    background: #f8fafc; border-radius: 6px; padding: 0.6rem 0.8rem;
    font-family: monospace; font-size: 0.8rem; max-height: 300px; overflow-y: auto;
    border: 1px solid #e2e8f0;
  }}
  .error-msg {{ color: #dc2626; font-weight: 500; }}
  .success-msg {{ color: #16a34a; font-weight: 500; }}
  .sep {{ color: #cbd5e1; margin: 0 6px; }}
  @media (max-width: 640px) {{
    body {{ padding: 1rem; }}
    .summary {{ flex-direction: column; }}
  }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>Text-to-SQL — Agent Trace Report</h1>
    <p class="subtitle">{total} run(s) &nbsp;·&nbsp; {matches} SQL match(es) &nbsp;·&nbsp; {exe_ok_count} execution success(es)</p>
  </header>
  <div class="summary">
    <div class="stat-card"><div class="label">Total Runs</div><div class="value blue">{total}</div></div>
    <div class="stat-card"><div class="label">SQL Matches</div><div class="value green">{matches}</div></div>
    <div class="stat-card"><div class="label">SQL Mismatches</div><div class="value red">{mismatches}</div></div>
    <div class="stat-card"><div class="label">Exec Success</div><div class="value green">{exe_ok_count}</div></div>
    <div class="stat-card"><div class="label">Exec Failure</div><div class="value red">{exe_fail_count}</div></div>
  </div>
  {cards_html}
</div>
</body>
</html>"""

    @staticmethod
    def _render_run_card(run: dict) -> str:
        q = html.escape(run.get("question") or "")
        schema = html.escape(run.get("schema") or "")
        gold_sql = run.get("gold_sql")
        gen_sql = run.get("sql") or ""
        sql_match = run.get("sql_match")
        exe_match = run.get("exe_match")
        er = run.get("execution_result") or {}
        er_success = er.get("success")
        er_error = er.get("error")
        er_data = er.get("data")
        candidates: list = run.get("candidates") or []
        groups: list = run.get("candidate_groups") or []
        routed_to_merge = run.get("routed_to_merge")

        card_cls = "card"
        if sql_match is True:
            card_cls += " match"
        elif sql_match is False:
            card_cls += " mismatch"

        if sql_match is True:
            badge_html = '<span class="badge match">✔ Match</span>'
        elif sql_match is False:
            badge_html = '<span class="badge mismatch">✘ Mismatch</span>'
        else:
            badge_html = ""

        route_badge = (
            '<span class="badge merge">🔀 Merge-Revision</span>'
            if routed_to_merge
            else '<span class="badge end">⏹ Direct END</span>'
        ) if routed_to_merge is not None else ""

        exec_badge = (
            '<span class="badge success">✓ Exec OK</span>'
            if er_success
            else '<span class="badge fail">✗ Exec Fail</span>'
        ) if er_success is not None else ""

        badges = " ".join(filter(None, [badge_html, route_badge, exec_badge]))
        ts = html.escape(run.get("timestamp") or "")
        idx = run.get("run", "?")

        gold_html = ""
        if gold_sql:
            gold_esc = html.escape(gold_sql)
            gold_html = (
                '<div class="field">'
                '<label>Gold SQL</label>'
                f'<pre class="sql">{gold_esc}</pre>'
                "</div>"
            )

        gen_esc = html.escape(gen_sql) if gen_sql else (
            '<span class="error-msg">(none generated)</span>'
        )
        gen_html = (
            '<div class="field">'
            '<label>Generated SQL</label>'
            f'<pre class="sql">{gen_esc}</pre>'
            "</div>"
        )

        cand_html = ""
        if candidates:
            items = "\n".join(
                f'<pre class="sql">{html.escape(c)}</pre>' for c in candidates
            )
            cand_html = (
                "<details>"
                f"<summary>Candidates ({len(candidates)})</summary>"
                f"{items}"
                "</details>"
            )

        groups_html = ""
        if groups:
            rows = "\n".join(
                TraceLogger._render_group_row(g) for g in groups
            )
            groups_html = (
                "<details>"
                f"<summary>Voting Results ({len(groups)} group(s))</summary>"
                '<table><thead><tr>'
                '<th>#</th><th>Votes</th><th>Status</th><th>SQL</th>'
                '</tr></thead><tbody>'
                f"{rows}</tbody></table>"
                "</details>"
            )

        exec_html = '<div class="field"><label>Execution Result</label>'
        if er_success:
            exec_html += '<span class="success-msg">✓ Success</span>'
            if er_data is not None:
                data_str = html.escape(str(er_data))
                if len(data_str) > 2000:
                    data_str = data_str[:2000] + " … (truncated)"
                exec_html += f'<div class="exec-data">{data_str}</div>'
        else:
            exec_html += f'<span class="error-msg">✗ Failed{": " + html.escape(str(er_error)) if er_error else ""}</span>'
        exec_html += "</div>"

        schema_html = (
            "<details>"
            "<summary>Schema</summary>"
            f'<pre class="code">{html.escape(schema[:3000])}</pre>'
            "</details>"
        ) if schema else ""

        q_escaped = html.escape(q)
        return f"""<div class="{card_cls}">
  <div class="card-header">
    {badges}
    <h2>Run #{idx}</h2>
    <span class="time">{ts}</span>
  </div>
  <div class="card-body">
    <div class="field">
      <label>Question</label>
      <div class="value">{q_escaped}</div>
    </div>
    {gold_html}
    {gen_html}
    {cand_html}
    {groups_html}
    {exec_html}
    {schema_html}
  </div>
</div>"""

    @staticmethod
    def _render_group_row(g: dict) -> str:
        query = html.escape(g.get("query_sample", ""))
        count = g.get("count", 0)
        status = g.get("status", "unknown")
        error = g.get("error")
        status_cls = "success-msg" if status == "success" else "error-msg"
        label = "✓ Success" if status == "success" else f"✗ {html.escape(str(error or 'Error'))}"
        return (
            f"<tr>"
            f"<td></td>"
            f"<td>{count}</td>"
            f"<td class=\"{status_cls}\">{label}</td>"
            f"<td class=\"sql-cell\"><pre>{query}</pre></td>"
            f"</tr>"
        )
