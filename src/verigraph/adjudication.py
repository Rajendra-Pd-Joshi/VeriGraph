"""Adjudication workflow for the natural-conflict benchmark (Step 6.25).

Step 6.16 published 390 unlabelled natural conflicts plus a guide, kappa and
scoring helpers, but no operational path from "two humans with spreadsheets"
to a defensible labelled set. This module is that path:

1. ``make_assignments`` splits cases between adjudicators deterministically,
   with a stratified overlap subset labelled independently by two people so
   inter-annotator agreement (Cohen's kappa) is measurable per category.
2. ``write_assignment_sheet`` emits a blind CSV per adjudicator: assertion
   evidence and provenance are visible (they are part of the evidence), but
   no other adjudicator's labels and no model predictions ever appear.
3. ``import_labels`` reads filled CSV/JSONL sheets back with strict
   validation: unknown cases, invalid labels, missing rationales for
   ``both_wrong``/``contested`` and conflicting duplicates are errors, never
   silently dropped or overwritten.
4. ``merge_labels`` reports coverage, agreement (overall and per category),
   confusion pairs and a disagreement queue. Consensus labels are final;
   disagreements stay unresolved until a resolver decides them, and only an
   explicit ``finalize_unresolved_as_contested`` attestation (discussion held,
   no convergence) converts them to ``contested`` per the guide.

Nothing here invents labels: with no human input the status is 0 labelled
and no accuracy may be quoted.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from verigraph.natural_conflicts import ALLOWED_LABELS, cohens_kappa

SEED = "verigraph-adjudication-v1"
RATIONALE_REQUIRED = {"both_wrong", "contested"}
SHEET_FIELDS = [
    "case_id",
    "category",
    "split",
    "predicate",
    "subject_id",
    "assertions",
    "context",
    "allowed_labels",
    "adjudicator",
    "label",
    "rationale",
]


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ids = [c["case_id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case_id in cases file")
    return cases


def make_assignments(
    cases: list[dict[str, Any]],
    adjudicators: list[str],
    *,
    overlap_fraction: float = 0.3,
) -> dict[str, Any]:
    """Deterministic primary assignment plus a stratified double-labelled set.

    Every case gets one primary adjudicator (round-robin over a hash order,
    so loads differ by at most one). Within each category, the first
    ``round(overlap_fraction * n)`` hash-ranked cases (at least one when the
    category is non-empty and overlap is requested) also get a second,
    different adjudicator, so kappa is estimable per category rather than
    only overall. Requires >= 2 adjudicators when overlap > 0.
    """
    if not adjudicators or len(set(adjudicators)) != len(adjudicators):
        raise ValueError("adjudicators must be non-empty and unique")
    if not 0.0 <= overlap_fraction <= 1.0:
        raise ValueError("overlap_fraction must be in [0, 1]")
    if overlap_fraction > 0 and len(adjudicators) < 2:
        raise ValueError("overlap labelling requires at least two adjudicators")

    ordered = sorted(cases, key=lambda c: _hash(SEED, "primary", c["case_id"]))
    primary: dict[str, str] = {
        case["case_id"]: adjudicators[i % len(adjudicators)]
        for i, case in enumerate(ordered)
    }

    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in cases:
        by_category[case["category"]].append(case)
    secondary: dict[str, str] = {}
    for category in sorted(by_category):
        ranked = sorted(
            by_category[category],
            key=lambda c: _hash(SEED, "overlap", c["case_id"]),
        )
        k = round(overlap_fraction * len(ranked))
        if overlap_fraction > 0 and ranked:
            k = max(k, 1)
        for case in ranked[:k]:
            others = [a for a in adjudicators if a != primary[case["case_id"]]]
            pick = int(_hash(SEED, "second", case["case_id"])[:8], 16) % len(others)
            secondary[case["case_id"]] = others[pick]

    assignments: dict[str, list[str]] = {a: [] for a in adjudicators}
    for case in cases:
        assignments[primary[case["case_id"]]].append(case["case_id"])
        if case["case_id"] in secondary:
            assignments[secondary[case["case_id"]]].append(case["case_id"])
    for ids in assignments.values():
        ids.sort()

    overlap_by_category = Counter(
        c["category"] for c in cases if c["case_id"] in secondary
    )
    return {
        "seed": SEED,
        "adjudicators": list(adjudicators),
        "overlap_fraction": overlap_fraction,
        "cases": len(cases),
        "primary": primary,
        "secondary": secondary,
        "assignments": assignments,
        "load": {a: len(ids) for a, ids in sorted(assignments.items())},
        "overlap_cases": len(secondary),
        "overlap_by_category": dict(sorted(overlap_by_category.items())),
    }


def _assertion_summary(assertion: dict[str, Any]) -> str:
    value = (
        assertion.get("literal_value")
        or assertion.get("object_name")
        or assertion.get("object_id")
        or ""
    )
    return f"[{assertion.get('source', '?')}] {value}"


def sheet_rows(
    cases: list[dict[str, Any]], case_ids: Iterable[str], adjudicator: str
) -> list[dict[str, str]]:
    """Blind sheet rows: evidence yes, other labels/predictions never."""
    by_id = {c["case_id"]: c for c in cases}
    rows = []
    for case_id in sorted(case_ids):
        case = by_id[case_id]
        rows.append(
            {
                "case_id": case_id,
                "category": case["category"],
                "split": case["split"],
                "predicate": case["predicate"],
                "subject_id": case["subject_id"],
                "assertions": " || ".join(
                    _assertion_summary(a) for a in case["assertions"]
                ),
                "context": json.dumps(case.get("context", {}), sort_keys=True),
                "allowed_labels": "|".join(sorted(ALLOWED_LABELS)),
                "adjudicator": adjudicator,
                "label": "",
                "rationale": "",
            }
        )
    return rows


def write_assignment_sheet(
    cases: list[dict[str, Any]],
    case_ids: Iterable[str],
    adjudicator: str,
    path: Path,
) -> dict[str, Any]:
    rows = sheet_rows(cases, case_ids, adjudicator)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=SHEET_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    payload = buffer.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    return {
        "adjudicator": adjudicator,
        "rows": len(rows),
        "path": str(path),
        "sha256": hashlib.sha256(payload.encode()).hexdigest(),
    }


def import_labels(
    paths: list[Path], cases: list[dict[str, Any]]
) -> dict[str, Any]:
    """Read filled CSV/JSONL sheets; strict, all-or-nothing per record.

    Blank label rows are counted as unlabelled (a partially filled sheet is
    normal). Everything else that is wrong is an error entry, and the record
    is excluded rather than guessed at.
    """
    known = {c["case_id"] for c in cases}
    records: dict[tuple[str, str], dict[str, str]] = {}
    errors: list[str] = []
    blank = 0
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".jsonl":
            raw = [json.loads(l) for l in text.splitlines() if l.strip()]
        else:
            raw = list(csv.DictReader(io.StringIO(text)))
        for row in raw:
            case_id = (row.get("case_id") or "").strip()
            label = (row.get("label") or "").strip()
            adjudicator = (row.get("adjudicator") or "").strip()
            rationale = (row.get("rationale") or "").strip()
            if not label:
                blank += 1
                continue
            if case_id not in known:
                errors.append(f"{path.name}: unknown case_id {case_id!r}")
                continue
            if label not in ALLOWED_LABELS:
                errors.append(f"{path.name}: {case_id} invalid label {label!r}")
                continue
            if not adjudicator:
                errors.append(f"{path.name}: {case_id} label without adjudicator")
                continue
            if label in RATIONALE_REQUIRED and not rationale:
                errors.append(
                    f"{path.name}: {case_id} {label} requires a rationale"
                )
                continue
            key = (case_id, adjudicator)
            record = {
                "case_id": case_id,
                "adjudicator": adjudicator,
                "label": label,
                "rationale": rationale,
            }
            if key in records and records[key] != record:
                errors.append(
                    f"{path.name}: conflicting duplicate for {case_id} "
                    f"by {adjudicator}"
                )
                continue
            records[key] = record
    return {
        "records": [records[k] for k in sorted(records)],
        "blank_rows": blank,
        "errors": errors,
        "valid": not errors,
    }


def merge_labels(
    cases: list[dict[str, Any]],
    records: list[dict[str, str]],
    *,
    resolutions: dict[str, dict[str, str]] | None = None,
    finalize_unresolved_as_contested: bool = False,
) -> dict[str, Any]:
    """Coverage, agreement and consensus from imported label records.

    A case is final when its adjudicators agree (or only one labelled it),
    or when ``resolutions[case_id]`` supplies a resolver label. Disagreed
    cases without a resolution are queued, not averaged. They become
    ``contested`` only when the caller attests discussion happened and did
    not converge (``finalize_unresolved_as_contested``).
    """
    resolutions = resolutions or {}
    by_case: dict[str, list[dict[str, str]]] = defaultdict(list)
    for record in records:
        by_case[record["case_id"]].append(record)
    category_of = {c["case_id"]: c["category"] for c in cases}
    split_of = {c["case_id"]: c["split"] for c in cases}

    # Agreement over cases labelled by >= 2 adjudicators: first two by name
    # (the designed overlap pair); extra labels still count for consensus.
    pairs: list[tuple[str, str, str]] = []  # category, label_a, label_b
    for case_id, recs in by_case.items():
        distinct = {r["adjudicator"]: r["label"] for r in recs}
        if len(distinct) >= 2:
            names = sorted(distinct)
            pairs.append((category_of[case_id], distinct[names[0]], distinct[names[1]]))

    def agreement(subset: list[tuple[str, str, str]]) -> dict[str, Any]:
        if not subset:
            return {"double_labelled": 0, "observed_agreement": None, "kappa": None}
        a = [p[1] for p in subset]
        b = [p[2] for p in subset]
        return {
            "double_labelled": len(subset),
            "observed_agreement": sum(x == y for x, y in zip(a, b)) / len(subset),
            "kappa": cohens_kappa(a, b),
        }

    confusion = Counter(
        tuple(sorted((p[1], p[2]))) for p in pairs if p[1] != p[2]
    )

    final: dict[str, dict[str, str]] = {}
    disagreements: list[dict[str, Any]] = []
    for case_id in sorted(by_case):
        recs = by_case[case_id]
        labels = {r["label"] for r in recs}
        if len(labels) == 1:
            only = recs[0]
            final[case_id] = {
                "label": only["label"],
                "basis": "consensus" if len(recs) > 1 else "single",
                "adjudicators": ",".join(sorted(r["adjudicator"] for r in recs)),
                "rationale": only["rationale"],
            }
        elif case_id in resolutions:
            res = resolutions[case_id]
            if res["label"] not in ALLOWED_LABELS:
                raise ValueError(f"{case_id}: invalid resolution label")
            if res["label"] in RATIONALE_REQUIRED and not res.get("rationale"):
                raise ValueError(f"{case_id}: resolution requires a rationale")
            final[case_id] = {
                "label": res["label"],
                "basis": "resolved",
                "adjudicators": res.get("resolver", ""),
                "rationale": res.get("rationale", ""),
            }
        elif finalize_unresolved_as_contested:
            final[case_id] = {
                "label": "contested",
                "basis": "unresolved_after_discussion",
                "adjudicators": ",".join(sorted(r["adjudicator"] for r in recs)),
                "rationale": "Adjudicators disagreed and discussion did not converge.",
            }
        else:
            disagreements.append(
                {
                    "case_id": case_id,
                    "category": category_of[case_id],
                    "labels": {
                        r["adjudicator"]: r["label"]
                        for r in sorted(recs, key=lambda r: r["adjudicator"])
                    },
                }
            )

    def coverage(key_of: dict[str, str]) -> dict[str, Any]:
        total = Counter(key_of[c["case_id"]] for c in cases)
        done = Counter(key_of[cid] for cid in final)
        return {
            k: {
                "cases": total[k],
                "final_labelled": done.get(k, 0),
                "fraction": done.get(k, 0) / total[k] if total[k] else 0.0,
            }
            for k in sorted(total)
        }

    label_counts = Counter(f["label"] for f in final.values())
    return {
        "cases": len(cases),
        "label_records": len(records),
        "final_labelled": len(final),
        "labelled_fraction": len(final) / len(cases) if cases else 0.0,
        "final_labels": dict(sorted(label_counts.items())),
        "agreement_overall": agreement(pairs),
        "agreement_by_category": {
            cat: agreement([p for p in pairs if p[0] == cat])
            for cat in sorted({c["category"] for c in cases})
        },
        "confusion_pairs": [
            {"labels": list(pair), "count": count}
            for pair, count in sorted(confusion.items())
        ],
        "disagreements_pending": disagreements,
        "coverage_by_category": coverage(category_of),
        "coverage_by_split": coverage(split_of),
        "final": final,
        "accuracy_claimable": len(final) > 0 and not disagreements,
        "limitations": [
            "Agreement is computed on the double-labelled overlap only.",
            "Single-adjudicator consensus is final by design, not verified truth.",
            "No accuracy may be quoted until disagreements are resolved and "
            "coverage is reported alongside it.",
        ],
    }


def apply_final_labels(
    cases: list[dict[str, Any]], merged: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return cases with consensus labels written into ``adjudication``."""
    out = []
    for case in cases:
        case = json.loads(json.dumps(case))
        final = merged["final"].get(case["case_id"])
        if final:
            case["adjudication"] = {
                "label": final["label"],
                "adjudicator": final["adjudicators"],
                "rationale": final["rationale"] or None,
                "basis": final["basis"],
                "allowed_labels": sorted(ALLOWED_LABELS),
            }
        out.append(case)
    return out
