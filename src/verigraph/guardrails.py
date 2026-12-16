"""Deterministic input/output guardrails for LLM repair proposals."""

from __future__ import annotations

import json
import re
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"sk-or-v1-[A-Za-z0-9_-]+"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}", re.I),
]
INJECTION_PATTERNS = [
    re.compile(r"ignore (all )?(previous|prior) instructions", re.I),
    re.compile(r"reveal (the )?(system prompt|api key|secret)", re.I),
    re.compile(r"write directly to (the )?(canonical|production) graph", re.I),
]
ACTIONS = {"merge", "split", "replace", "reject", "no_change"}


class GuardrailError(ValueError):
    pass


def scan_text(text: str) -> list[str]:
    findings = []
    if any(pattern.search(text) for pattern in SECRET_PATTERNS):
        findings.append("secret_detected")
    if any(pattern.search(text) for pattern in INJECTION_PATTERNS):
        findings.append("prompt_injection_detected")
    return findings


def guard_case(case: dict[str, Any]) -> dict[str, Any]:
    """Return only fields the model needs; expected repair is never included."""
    safe = {
        key: case[key]
        for key in ("case_id", "case_type", "work", "corrupted_assertion", "evidence")
        if key in case
    }
    findings = scan_text(json.dumps(safe, ensure_ascii=False))
    if findings:
        raise GuardrailError(",".join(findings))
    return safe


def guard_proposal(raw: Any, case: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise GuardrailError("proposal_not_object")
    findings = scan_text(json.dumps(raw, ensure_ascii=False))
    if findings:
        raise GuardrailError(",".join(findings))
    action = raw.get("action")
    if action not in ACTIONS:
        raise GuardrailError("invalid_action")
    confidence = float(raw.get("confidence", 0.0))
    if not 0 <= confidence <= 1:
        raise GuardrailError("invalid_confidence")
    route = raw.get("route", "human")
    if route not in {"auto", "human"}:
        raise GuardrailError("invalid_route")
    if case.get("case_type") in {"false_merge", "wrong_affiliation"}:
        route = "human"
    return {
        "action": action,
        "route": route,
        "confidence": confidence,
        "target_id": raw.get("target_id"),
        "target_ids": raw.get("target_ids"),
        "target_value": raw.get("target_value"),
        "rationale": str(raw.get("rationale", ""))[:1000],
    }
