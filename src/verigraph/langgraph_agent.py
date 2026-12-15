"""Real LangGraph repair workflow with checkpointed human review."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from verigraph.agent import RepairProposal, RepairProvider, RepairTools


class GraphState(TypedDict, total=False):
    case: dict[str, Any]
    context: dict[str, Any]
    evidence: list[dict[str, Any]]
    proposal: dict[str, Any]
    validation: dict[str, Any]
    status: str
    review_decision: str
    trace: list[str]


def build_repair_graph(provider: RepairProvider | None = None):
    tools = RepairTools(provider)

    def get_context(state: GraphState) -> GraphState:
        return {
            "context": tools.get_case_context(state["case"]),
            "trace": [*state.get("trace", []), "get_case_context"],
        }

    def get_evidence(state: GraphState) -> GraphState:
        return {
            "evidence": tools.get_source_evidence(state["case"]),
            "trace": [*state.get("trace", []), "get_source_evidence"],
        }

    def submit_proposal(state: GraphState) -> GraphState:
        proposal = tools.submit_proposal(state["case"])
        return {
            "proposal": asdict(proposal),
            "trace": [*state.get("trace", []), "submit_proposal"],
        }

    def validate_proposal(state: GraphState) -> GraphState:
        proposal = RepairProposal(**state["proposal"])
        validation = tools.validate_proposal(proposal)
        return {
            "validation": validation,
            "trace": [*state.get("trace", []), "validate_proposal"],
        }

    def route_after_validation(state: GraphState) -> str:
        if not state["validation"]["valid"]:
            return "rejected"
        if state["proposal"].get("route") == "human":
            return "human_review"
        return "auto_accept"

    def rejected(state: GraphState) -> GraphState:
        return {
            "status": "rejected_by_validator",
            "trace": [*state.get("trace", []), "rejected_by_validator"],
        }

    def auto_accept(state: GraphState) -> GraphState:
        return {
            "status": "auto_accept_candidate",
            "trace": [*state.get("trace", []), "auto_accept_candidate"],
        }

    def human_review(state: GraphState) -> GraphState:
        decision = interrupt(
            {
                "case_id": state["case"]["case_id"],
                "case_type": state["case"]["case_type"],
                "proposal": state["proposal"],
                "question": "Approve, reject, or request changes for this repair?",
            }
        )
        return {
            "status": "human_review_complete",
            "review_decision": str(decision),
            "trace": [*state.get("trace", []), "human_review"],
        }

    graph = StateGraph(GraphState)
    graph.add_node("get_context", get_context)
    graph.add_node("get_evidence", get_evidence)
    graph.add_node("submit_proposal", submit_proposal)
    graph.add_node("validate_proposal", validate_proposal)
    graph.add_node("rejected", rejected)
    graph.add_node("auto_accept", auto_accept)
    graph.add_node("human_review", human_review)
    graph.add_edge(START, "get_context")
    graph.add_edge("get_context", "get_evidence")
    graph.add_edge("get_evidence", "submit_proposal")
    graph.add_edge("submit_proposal", "validate_proposal")
    graph.add_conditional_edges(
        "validate_proposal",
        route_after_validation,
        {
            "rejected": "rejected",
            "human_review": "human_review",
            "auto_accept": "auto_accept",
        },
    )
    graph.add_edge("rejected", END)
    graph.add_edge("auto_accept", END)
    graph.add_edge("human_review", END)
    return graph.compile(checkpointer=MemorySaver())


def run_case(graph, case: dict[str, Any]) -> dict[str, Any]:
    config = {"configurable": {"thread_id": case["case_id"]}}
    result = graph.invoke({"case": case, "trace": []}, config=config)
    if "__interrupt__" in result:
        result = {**result, "status": "human_review"}
    return result


def resume_case(graph, case_id: str, decision: str) -> dict[str, Any]:
    config = {"configurable": {"thread_id": case_id}}
    return graph.invoke(Command(resume=decision), config=config)


def run_benchmark(cases_path: Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in cases_path.open(encoding="utf-8")]
    graph = build_repair_graph()
    results = [run_case(graph, case) for case in cases]
    return {
        "cases": len(results),
        "statuses": dict(Counter(result["status"] for result in results)),
        "actions": dict(Counter(result["proposal"]["action"] for result in results)),
    }
