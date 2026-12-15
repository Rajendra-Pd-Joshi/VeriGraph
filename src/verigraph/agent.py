"""Repair-agent workflow with typed tools and deterministic validation.

The workflow nodes mirror the LangGraph design. LangGraph is declared as a
project dependency for deployment; the deterministic runner keeps tests and
benchmark execution dependency-light.
"""

from __future__ import annotations

import json
import os
import sqlite3
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from verigraph.evaluation import hybrid

ACTIONS = {"merge", "split", "replace", "reject", "no_change"}


@dataclass
class RepairProposal:
    case_id: str
    action: str
    route: str
    confidence: float
    target_id: str | None = None
    target_ids: list[str] | None = None
    target_value: str | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    rationale: str = ""
    validation: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentState:
    case: dict[str, Any]
    proposal: RepairProposal | None = None
    status: str = "pending"
    trace: list[str] = field(default_factory=list)


class RepairProvider(Protocol):
    def propose(self, case: dict[str, Any]) -> dict[str, Any]: ...


class HybridProvider:
    """Deterministic hybrid provider used until an LLM is configured."""

    def propose(self, case: dict[str, Any]) -> dict[str, Any]:
        return hybrid(case)


class OpenAICompatibleProvider:
    """Provider adapter for an OpenAI-compatible chat endpoint.

    Configuration comes from VERIGRAPH_LLM_BASE_URL, VERIGRAPH_LLM_MODEL and
    VERIGRAPH_LLM_API_KEY. No request is made unless this provider is chosen.
    """

    def __init__(self) -> None:
        self.base_url = os.environ["VERIGRAPH_LLM_BASE_URL"].rstrip("/")
        self.model = os.environ["VERIGRAPH_LLM_MODEL"]
        self.api_key = os.environ["VERIGRAPH_LLM_API_KEY"]

    def propose(self, case: dict[str, Any]) -> dict[str, Any]:
        prompt = {
            "task": "Propose one graph repair as JSON with action, route, confidence, target_id, target_ids, target_value, rationale.",
            "case": {key: case[key] for key in ("case_type", "work", "corrupted_assertion", "evidence")},
        }
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": json.dumps(prompt)}],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            }
        ).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.load(response)
        return json.loads(result["choices"][0]["message"]["content"])


class RepairTools:
    """Typed tool boundary. Tools propose and validate; they never write graph facts."""

    def __init__(self, provider: RepairProvider | None = None) -> None:
        self.provider = provider or HybridProvider()

    def get_case_context(self, case: dict[str, Any]) -> dict[str, Any]:
        return {
            "case_id": case["case_id"],
            "case_type": case["case_type"],
            "work": case["work"],
            "corrupted_assertion": case["corrupted_assertion"],
        }

    def get_source_evidence(self, case: dict[str, Any]) -> list[dict[str, Any]]:
        return case.get("evidence", [])

    def submit_proposal(self, case: dict[str, Any]) -> RepairProposal:
        raw = self.provider.propose(case)
        return RepairProposal(
            case_id=case["case_id"],
            action=raw.get("action", "no_change"),
            route=raw.get("route", "human"),
            confidence=float(raw.get("confidence", 0.0)),
            target_id=raw.get("target_id"),
            target_ids=raw.get("target_ids"),
            target_value=raw.get("target_value"),
            evidence=self.get_source_evidence(case),
            rationale=raw.get("rationale", "Evidence-backed hybrid proposal."),
        )

    def validate_proposal(self, proposal: RepairProposal) -> dict[str, Any]:
        errors: list[str] = []
        if proposal.action not in ACTIONS:
            errors.append("invalid_action")
        if not 0 <= proposal.confidence <= 1:
            errors.append("invalid_confidence")
        if proposal.action in {"merge", "replace"} and not (
            proposal.target_id or proposal.target_value
        ):
            errors.append("missing_target")
        if proposal.action == "split" and not proposal.target_ids:
            errors.append("missing_target_ids")
        if proposal.action != "no_change" and not proposal.evidence:
            errors.append("missing_evidence")
        return {"valid": not errors, "errors": errors}


class RepairAgent:
    def __init__(self, provider: RepairProvider | None = None) -> None:
        self.tools = RepairTools(provider)

    def run(self, case: dict[str, Any]) -> AgentState:
        state = AgentState(case=case)
        state.trace.append("get_case_context")
        self.tools.get_case_context(case)
        state.trace.append("get_source_evidence")
        self.tools.get_source_evidence(case)
        state.trace.append("submit_proposal")
        state.proposal = self.tools.submit_proposal(case)
        state.trace.append("validate_proposal")
        state.proposal.validation = self.tools.validate_proposal(state.proposal)
        if not state.proposal.validation["valid"]:
            state.status = "rejected_by_validator"
        elif state.proposal.route == "human":
            state.status = "human_review"
        else:
            state.status = "auto_accept_candidate"
        state.trace.append(state.status)
        return state


def run_agent_queue(cases_path: Path, database_path: Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in cases_path.open(encoding="utf-8")]
    agent = RepairAgent()
    states = [agent.run(case) for case in cases]
    connection = sqlite3.connect(database_path)
    with connection:
        connection.execute("DROP TABLE IF EXISTS repair_proposals")
        connection.execute("DROP TABLE IF EXISTS review_queue")
        connection.execute(
            """CREATE TABLE repair_proposals (
                case_id TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                route TEXT NOT NULL,
                confidence REAL NOT NULL,
                status TEXT NOT NULL,
                proposal_json TEXT NOT NULL,
                trace_json TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE review_queue (
                case_id TEXT PRIMARY KEY,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            )"""
        )
        for state in states:
            assert state.proposal is not None
            connection.execute(
                "INSERT INTO repair_proposals VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    state.case["case_id"],
                    state.proposal.action,
                    state.proposal.route,
                    state.proposal.confidence,
                    state.status,
                    json.dumps(asdict(state.proposal), sort_keys=True),
                    json.dumps(state.trace),
                ),
            )
            if state.status == "human_review":
                connection.execute(
                    "INSERT INTO review_queue (case_id, reason) VALUES (?, ?)",
                    (state.case["case_id"], state.case["case_type"]),
                )
    from collections import Counter

    return {
        "cases": len(states),
        "statuses": dict(Counter(state.status for state in states)),
        "actions": dict(Counter(state.proposal.action for state in states if state.proposal)),
    }
