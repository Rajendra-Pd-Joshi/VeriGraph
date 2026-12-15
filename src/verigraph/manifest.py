"""Snapshot manifest validation and checksum helpers."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from verigraph.config import LOCKED_PHASE_A_SOURCES

_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_SNAPSHOT_ID = re.compile(r"^verigraph-phase-a-[0-9]{8}T[0-9]{6}Z$")


def canonical_json_sha256(data: Any) -> str:
    """Hash JSON data independent of key order and whitespace."""
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def file_sha256(path: str | Path) -> str:
    """Return the SHA-256 checksum of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_manifest(manifest: dict[str, Any]) -> None:
    """Validate the invariants that JSON Schema alone cannot express clearly."""
    if manifest.get("schema_version") != "1.0.0":
        raise ValueError("Unsupported manifest schema_version")
    if not _SNAPSHOT_ID.match(str(manifest.get("snapshot_id", ""))):
        raise ValueError("Invalid snapshot_id")
    if not _SHA256.match(str(manifest.get("cohort_config_sha256", ""))):
        raise ValueError("Invalid cohort_config_sha256")
    if manifest.get("status") not in {"complete", "partial", "failed"}:
        raise ValueError("Invalid manifest status")

    sources = manifest.get("sources", [])
    names = tuple(source.get("name") for source in sources)
    if names != LOCKED_PHASE_A_SOURCES:
        raise ValueError(
            f"Manifest sources must be {LOCKED_PHASE_A_SOURCES}, got {names}"
        )

    for source in sources:
        if source["name"] == "crossref":
            selected = source.get("query", {}).get("select", [])
            if "abstract" in selected:
                raise ValueError("Crossref abstract must not be selected")
        for file_info in source.get("files", []):
            if not _SHA256.match(str(file_info.get("sha256", ""))):
                raise ValueError(f"Invalid file checksum for {file_info.get('path')}")
