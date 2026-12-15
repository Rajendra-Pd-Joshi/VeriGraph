"""Load and validate VeriGraph's locked Phase A configuration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LOCKED_PHASE_A_SOURCES = ("openalex", "crossref", "ror")


def load_json(path: str | Path) -> dict[str, Any]:
    """Load a JSON object from *path*."""
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def validate_sources(config: dict[str, Any]) -> None:
    """Ensure the Phase A source cut has not drifted silently."""
    phase_a = tuple(item["name"] for item in config.get("phase_a", []))
    if phase_a != LOCKED_PHASE_A_SOURCES:
        raise ValueError(
            f"Phase A sources must be {LOCKED_PHASE_A_SOURCES}, got {phase_a}"
        )

    for item in config.get("optional_validation_only", []):
        if item.get("benchmark_dependency"):
            raise ValueError(
                f"Optional source {item.get('name')} cannot be a benchmark dependency"
            )
