# LiteSQL-Agent

A lightweight, local-first Text-to-SQL agent that generates SQL queries from natural language using two fine-tuned small language models served via LM Studio. Implements the **CSC-SQL** approach (Lei Sheng) — parallel candidate sampling with execution-based voting, plus conditional merge-revision when consensus is weak.

Designed for modest hardware (Intel Iris Xe + 16 GB shared RAM). Uses SLM-SQL-0.6B for candidate generation and CSC-SQL-Merge-0.5B for merge-revision.

## Pipeline

```
start
  │
  sample_candidates       Phase 1: N=5 parallel SQL generations (SLM-SQL-0.6B, temp=0.5)
  │
  cluster_and_vote        Phase 2: Execute every candidate → group by
  │                       identical result matrices → sort by vote count
  │
  ┌────────┴────────┐
  │                 │
  END    merge_revision    Phase 3 (conditional):
                │          If top group has ≥3 success votes → END.
                │          Otherwise, feed top-2 conflicting groups
                │          to revision model (CSC-SQL-Merge-0.5B, temp=0).
                │
               END
```

## Project structure

```
LiteSQL-Agent/
├── environment/           ← demo.db, create.sql, question.json
├── logs/                  ← auto-created; timestamped per session
├── src/
│   ├── config.py          ← all settings (loaded from .env)
│   ├── logger.py          ← file + console logging + HTML trace report
│   ├── models.py          ← ExecutionResult dataclass
│   ├── llm.py             ← LM Studio LLM singleton + retry logic
│   ├── database.py        ← SQLite introspection, query execution, DDL formatting
│   ├── parsers.py         ← SQL extraction from LLM output
│   ├── state.py           ← LangGraph AgentState TypedDict
│   ├── nodes.py           ← pipeline node functions (sampling, voting, revision)
│   ├── graph.py           ← StateGraph assembly + routing
│   └── runner.py          ← run_agent() entry point
├── main.py                ← single-question CLI
├── evaluate.py            ← batch eval against question.json
├── evaluate_bird.py       ← BIRD dev-set evaluation
├── evaluate_spider.py     ← Spider dev-set evaluation
├── requirements.txt
├── .env
└── README.md
```

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Place your data files in environment/
#    - demo.db          SQLite database
#    - create.sql       DDL schema (used as prompt context)
#    - question.json    Evaluation questions with gold SQL

# 3. Start LM Studio with the models loaded:
#    - SLM-SQL-0.6B         → generation model (Phase 1)
#    - CSC-SQL-Merge-0.5B   → revision model (Phase 3)
#    Set server port to 1234 (default).

# 4. Edit .env if your LM Studio endpoint differs from defaults
```

Both models are GGUF quantized and available on HuggingFace:
- `hf.co/frizynn/SLM-SQL-0.6B-GGUF`
- `hf.co/frizynn/CscSQL-Merge-Qwen2.5-Coder-0.5B-Instruct-GGUF`

### Dataset setup

**Custom questions** — create `environment/question.json` with the format:
```json
[
  {
    "id": 1,
    "english_question": "Who are the top 5 customers by total spend?",
    "sql_answer": "SELECT ..."
  }
]
```

**BIRD dev set** — download and extract into `dev/dev_20240627/`:
```bash
# You need the BIRD dev set (dev_20240627) from:
# https://bird-bench.github.io/
# Expected structure:
# dev/
# └── dev_20240627/
#     ├── dev.json
#     ├── dev_tied_append.json
#     ├── dev_tables.json
#     └── dev_databases/dev_databases/{db_id}/{db_id}.sqlite
```

**Spider dev set** — download and extract into `spider_data/`:
```bash
# You need the Spider dataset from:
# https://yale-lily.github.io/spider
# Expected structure:
# spider_data/
# └── spider_data/
#     ├── dev.json
#     ├── tables.json
#     └── database/{db_id}/{db_id}.sqlite
```

## Usage

### Single question
```bash
python main.py
python main.py --question "Who are the top 5 customers by total spend?"
```

### Batch evaluation
```bash
# Against environment/question.json (exact SQL match)
python evaluate.py

# Against BIRD dev set
python evaluate_bird.py --max-questions 20

# Against Spider dev set
python evaluate_spider.py --max-questions 50
```

### Metrics

| Metric | Description |
|--------|-------------|
| **EM** (Exact Match) | Normalised SQL string equality |
| **EXE** (Execution Accuracy) | Result-set equality after execution |

## Configuration (.env)

| Variable | Default | Description |
|----------|---------|-------------|
| `LM_STUDIO_BASE_URL` | `http://localhost:1234/v1` | LM Studio server endpoint |
| `GENERATION_MODEL` | `slm-sql-0.6b` | Model for Phase 1 candidate generation |
| `REVISION_MODEL` | `cscsql-merge-qwen2.5-coder-0.5b-instruct` | Model for Phase 3 merge-revision |
| `NUM_SAMPLES` | `5` | Number of parallel candidates in Phase 1 |
| `TEMPERATURE` | `0.0` | Default sampling temperature |
| `MAX_RETRIES` | `3` | Retry attempts on LLM failure |

## Pipeline details

### Phase 1 — Candidate sampling
Generates `NUM_SAMPLES` SQL candidates using `GENERATION_MODEL` with `temperature=0.5`. Each candidate is generated independently with the same prompt (schema + question), producing diverse SQL strategies.

### Phase 2 — Execution + clustering
Every candidate is executed against the SQLite database. Results are grouped by identical output (data or error). Groups are sorted by vote frequency descending.

### Phase 3 — Merge-revision (conditional)
If the top group has a successful execution with ≥3 votes, it is accepted as the final answer. Otherwise, the top-2 conflicting groups are sent to `REVISION_MODEL` (temperature=0) for deterministic resolution.

## References

- Lei Sheng, CSC-SQL / SLM-SQL — Small language models for Text-to-SQL
- [BIRD Benchmark](https://bird-bench.github.io/)
- [Spider Benchmark](https://yale-lily.github.io/spider)
