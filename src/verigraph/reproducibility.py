"""Deterministic artefact checks for CI (Step 6.22).

Verifies that the committed benchmark artefacts still match their own
manifests (SHA-256 + case count) and that every committed JSON report
parses. This proves the artefacts were not silently edited after the
recorded run; it does not re-derive them from source snapshots, which
are deliberately not committed (size/licence), so full end-to-end
reproduction still needs the snapshot fetch scripts.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_cases_manifest(directory: str | Path) -> dict:
    """Check ``cases.jsonl`` against ``manifest.json`` in *directory*."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    cases_path = directory / "cases.jsonl"
    actual_sha = sha256_file(cases_path)
    lines = [line for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for line in lines:  # every case must be valid JSON, not just hashed
        json.loads(line)
    return {
        "benchmark": manifest.get("benchmark"),
        "expected_cases": manifest.get("cases"),
        "actual_cases": len(lines),
        "sha256_matches": actual_sha == manifest.get("cases_sha256"),
        "ok": actual_sha == manifest.get("cases_sha256")
        and len(lines) == manifest.get("cases"),
    }


def verify_json_tree(root: str | Path, subdirs: tuple[str, ...] = ("reports", "config", "schemas")) -> dict:
    root = Path(root)
    checked: list[str] = []
    errors: list[str] = []
    for subdir in subdirs:
        for path in sorted((root / subdir).rglob("*.json")):
            relative = path.relative_to(root).as_posix()
            try:
                json.loads(path.read_text(encoding="utf-8"))
                checked.append(relative)
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append(f"{relative}: {type(exc).__name__}")
    return {"checked": checked, "errors": errors, "ok": not errors}


def check_ignore_rules(root: str | Path) -> dict:
    """Secrets and bulk data must stay out of git and the Docker context."""
    root = Path(root)
    gitignore = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    dockerignore = (root / ".dockerignore").read_text(encoding="utf-8").splitlines()
    required_git = [".env", ".venv/", "data/snapshots/", "*.sqlite"]
    required_docker = [".env", ".venv", "data/snapshots/"]
    missing = [f".gitignore:{rule}" for rule in required_git if rule not in gitignore]
    missing += [f".dockerignore:{rule}" for rule in required_docker if rule not in dockerignore]
    return {"missing": missing, "ok": not missing}
