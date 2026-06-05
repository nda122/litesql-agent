from __future__ import annotations

from typing import List, Optional

from typing_extensions import TypedDict

from src.models import ExecutionResult


class AgentState(TypedDict):
    question: str
    schema: str
    db_path: str
    candidates: List[str]
    candidate_groups: List[dict]
    sql: Optional[str]
    error: Optional[str]
    execution_result: Optional[ExecutionResult]
