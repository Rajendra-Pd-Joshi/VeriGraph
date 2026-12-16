"""Publishable-tree secret scanning (Step 6.22).

The scanner reports only ``path:line:rule`` — never the matched text — so
its own output is safe to paste into CI logs and reports. It is a
tripwire for accidentally committed credentials, not a proof that a tree
contains no secrets: novel formats and split/encoded values can evade
any pattern list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Each pattern requires a plausible credential body, so the regex sources
# themselves (and placeholder examples) do not match.
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("openrouter-key", re.compile(r"sk-or-v1-[A-Za-z0-9_-]{16,}")),
    ("openai-style-key", re.compile(r"(?<![A-Za-z0-9_-])sk-(?!or-v1-)[A-Za-z0-9_-]{32,}")),
    ("github-token", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}")),
    ("github-pat", re.compile(r"github_pat_[A-Za-z0-9_]{40,}")),
    ("aws-access-key", re.compile(r"(?<![A-Z0-9])AKIA[A-Z0-9]{16}(?![A-Z0-9])")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer-token", re.compile(r"Bearer\s+[A-Za-z0-9._-]{32,}", re.I)),
)

_EXCLUDED_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules"}
_EXCLUDED_PREFIXES = ("data/snapshots/", "data/raw/")
_BINARY_SUFFIXES = {".sqlite", ".duckdb", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz"}
_MAX_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str

    def __str__(self) -> str:  # never includes the matched secret
        return f"{self.path}:{self.line}:{self.rule}"


def scan_text(text: str, path: str = "<text>") -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in _RULES:
            if pattern.search(line):
                findings.append(Finding(path=path, line=number, rule=rule))
    return findings


def iter_publishable_files(root: Path) -> tuple[list[Path], list[str]]:
    """Files a commit could plausibly include, plus what was skipped."""
    files: list[Path] = []
    skipped: list[str] = []
    for candidate in sorted(root.rglob("*")):
        if not candidate.is_file():
            continue
        relative = candidate.relative_to(root).as_posix()
        parts = set(candidate.relative_to(root).parts)
        if parts & _EXCLUDED_DIRS or relative.startswith(_EXCLUDED_PREFIXES):
            continue
        if relative.startswith("data/rdf") or candidate.suffix.lower() in _BINARY_SUFFIXES:
            skipped.append(relative)
            continue
        if candidate.stat().st_size > _MAX_BYTES:
            skipped.append(relative)
            continue
        files.append(candidate)
    return files, skipped


def scan_tree(root: str | Path) -> dict:
    root = Path(root)
    files, skipped = iter_publishable_files(root)
    findings: list[Finding] = []
    undecodable: list[str] = []
    for file in files:
        relative = file.relative_to(root).as_posix()
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            undecodable.append(relative)
            continue
        findings.extend(scan_text(text, relative))
    return {
        "files_scanned": len(files) - len(undecodable),
        "skipped": skipped,
        "undecodable": undecodable,
        "findings": [str(f) for f in findings],
    }
