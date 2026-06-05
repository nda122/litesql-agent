from __future__ import annotations

import logging

from langgraph.graph import END, StateGraph

from src.nodes import (
    cluster_and_vote_node,
    merge_revision_node,
    sample_candidates_node,
)
from src.state import AgentState


def _route_after_cluster(state: AgentState) -> str:
    groups = state.get("candidate_groups", [])
    if groups and groups[0]["status"] == "success" and groups[0]["count"] >= 3:
        logging.info(
            "[route] high-confidence consensus  count=%d  → END",
            groups[0]["count"],
        )
        return END
    logging.info("[route] ambiguity / fault detected  → merge_revision")
    return "merge_revision"


def build_graph() -> StateGraph:
    wf = StateGraph(AgentState)

    wf.add_node("sample_candidates", sample_candidates_node)
    wf.add_node("cluster_and_vote", cluster_and_vote_node)
    wf.add_node("merge_revision", merge_revision_node)

    wf.set_entry_point("sample_candidates")

    wf.add_edge("sample_candidates", "cluster_and_vote")

    wf.add_conditional_edges(
        "cluster_and_vote",
        _route_after_cluster,
        {END: END, "merge_revision": "merge_revision"},
    )

    wf.add_edge("merge_revision", END)

    return wf.compile()


sql_agent = build_graph()
