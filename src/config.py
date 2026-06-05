from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "slm-sql-0.6b")
REVISION_MODEL = os.getenv("REVISION_MODEL", "cscsql-merge-qwen2.5-coder-0.5b-instruct")
NUM_SAMPLES = int(os.getenv("NUM_SAMPLES", "5"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.0"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

DB_PATH: Path = PROJECT_ROOT / os.getenv("DB_PATH", "environment/demo.db")
SCHEMA_PATH: Path = PROJECT_ROOT / os.getenv("SCHEMA_PATH", "environment/create.sql")
QUESTIONS_PATH: Path = PROJECT_ROOT / os.getenv("QUESTIONS_PATH", "environment/question.json")

LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
LANGFUSE_ENABLED: bool = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY)
