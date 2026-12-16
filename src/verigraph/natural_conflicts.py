"""Natural cross-source conflict benchmark (Step 6.16).

Unlike the controlled-corruption benchmark, these cases are real disagreements
observed in the integrated graph. They are deliberately *unlabelled*: a
conflict between two sources is not proof that either source is wrong, and
many cases (work-type taxonomy, title variants, institution name variants)
may turn out to be ``both_acceptable`` once a human adjudicates them.

This module therefore provides three things and nothing more:

1. deterministic extraction of conflict cases with full assertion provenance;
2. adjudication validation and inter-annotator agreement (Cohen's kappa);
3. prediction scoring that only counts adjudicated cases and reports
   contested / insufficient-evidence cases separately instead of silently
   treating them as errors.

No accuracy number may be quoted from this benchmark until cases carry
human adjudication labels (see docs/ADJUDICATION_GUIDE.md).
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

BENCHMARK_NAME = "verigraph-natural-conflicts"
BENCHMARK_VERSION = "0.1.0"
SEED = "verigraph-natural-conflicts-v1"
DEFAULT_CAP_PER_CATEGORY = 60

# Labels an adjudicator may assign. ``contested`` is a first-class outcome:
# it means competent adjudicators could reasonably disagree, so the case is
# excluded from headline accuracy and reported on its own.
ALLOWED_LABELS = {
    "first_correct",
    "second_correct",
    "both_acceptable",
    "both_wrong",
    "insufficient_evidence",
    "contested",
    "not_a_conflict",
}

# Work-type pairs that are plausibly the same concept in two taxonomies.
# This is a triage feature for sampling/adjudication, NOT a label.
TAXONOMY_EQUIVALENT_PAIRS = {
    frozenset({"article", "journal-article"}),
    frozenset({"conference-paper", "proceedings-article"}),
    frozenset({"posted-content", "preprint"}),
}


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _split(subject_id: str) -> str:
    """60/20/20 split by subject hash, so one subject stays in one split."""
    bucket = int(_hash(SEED, "split", subject_id)[:8], 16) % 100
    return "train" if bucket < 60 else "validation" if bucket < 80 else "test"


def normalize_text(value: str) -> str:
    """Lowercase, strip markup/entities/accents/punctuation, collapse space."""
    text = html.unescape(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return " ".join(text.split())


def _similarity(a: str, b: str) -> float:
    return round(SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio(), 4)


def _case(
    category: str,
    subject_id: str,
    predicate: str,
    assertions: list[dict[str, Any]],
    *,
    context: dict[str, Any] | None = None,
    features: dict[str, Any] | None = None,
) -> dict[str, Any]:
    # Deterministic pseudo-random A/B ordering: adjudicators see "first" and
    # "second" assertions without a fixed source always occupying one slot,
    # while provenance (source, record id) stays attached to each assertion.
    ordered = sorted(
        assertions,
        key=lambda a: _hash(SEED, "order", subject_id, predicate, a["assertion_id"]),
    )
    return {
        "case_id": "natural:" + _hash(SEED, category, subject_id, predicate)[:24],
        "category": category,
        "subject_id": subject_id,
        "predicate": predicate,
        "split": _split(subject_id),
        "assertions": ordered,
        "context": context or {},
        "features": features or {},
        "adjudication": {
            "label": None,
            "adjudicator": None,
            "rationale": None,
            "allowed_labels": sorted(ALLOWED_LABELS),
        },
    }


def load_ror_names(path: Path) -> dict[str, str]:
    """ROR id -> display name from a ROR organizations JSONL snapshot.

    Candidate institutions are often stub entities in the graph (id only, no
    name assertion); this fills names where the snapshot has them. Candidates
    still unnamed must be resolved by the adjudicator from the ROR id.
    """
    names: dict[str, str] = {}
    for line in path.open(encoding="utf-8"):
        record = json.loads(line)
        display = next(
            (n["value"] for n in record.get("names", []) if "ror_display" in n.get("types", [])),
            None,
        )
        if record.get("id") and display:
            names[record["id"]] = display
    return names


class _Graph:
    def __init__(
        self, database_path: Path, ror_names: dict[str, str] | None = None
    ) -> None:
        self.ror_names = ror_names or {}
        self.connection = sqlite3.connect(database_path)
        self.connection.row_factory = sqlite3.Row
        self.entities = {
            row["entity_id"]: dict(row)
            for row in self.connection.execute("SELECT * FROM entities")
        }
        self.assertions = [
            dict(row)
            for row in self.connection.execute(
                """SELECT a.*, s.source AS source
                   FROM assertions a
                   LEFT JOIN source_records s
                     ON s.source_record_id = a.source_record_id"""
            )
        ]
        self.by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for assertion in self.assertions:
            self.by_subject[assertion["subject_id"]].append(assertion)

    def public(self, assertion: dict[str, Any]) -> dict[str, Any]:
        return {
            "assertion_id": assertion["assertion_id"],
            "predicate": assertion["predicate"],
            "object_id": assertion["object_id"],
            "object_name": (
                self.entities.get(assertion["object_id"] or "", {}).get("canonical_name")
                or self.first_value(assertion["object_id"] or "", "name")
                or self.ror_names.get(assertion["object_id"] or "")
            ),
            "literal_value": assertion["literal_value"],
            "status": assertion["status"],
            "source": assertion["source"],
            "source_record_id": assertion["source_record_id"],
            "evidence": json.loads(assertion["evidence_json"] or "{}"),
        }

    def values(self, subject_id: str, predicate: str) -> list[dict[str, Any]]:
        return [a for a in self.by_subject.get(subject_id, []) if a["predicate"] == predicate]

    def first_value(self, subject_id: str, predicate: str) -> str | None:
        rows = self.values(subject_id, predicate)
        return rows[0]["literal_value"] if rows else None


def _contested_cases(graph: _Graph) -> list[dict[str, Any]]:
    """Single-valued fields where two sources disagree (status='contested')."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for assertion in graph.assertions:
        if assertion["status"] == "contested":
            groups[(assertion["subject_id"], assertion["predicate"])].append(assertion)

    category_by_predicate = {
        "work_type": "work_type_taxonomy",
        "title": "title_variant",
        "publication_year": "publication_year_conflict",
    }
    cases = []
    for (subject_id, predicate), group in sorted(groups.items()):
        values = sorted({a["literal_value"] for a in group if a["literal_value"]})
        if len(values) < 2:
            continue
        features: dict[str, Any] = {"distinct_values": values}
        if predicate == "work_type":
            features["taxonomy_equivalent_candidate"] = (
                frozenset(values) in TAXONOMY_EQUIVALENT_PAIRS
            )
        elif predicate == "title":
            features["normalized_equal"] = len({normalize_text(v) for v in values}) == 1
            features["title_similarity"] = _similarity(values[0], values[-1])
            features["one_is_prefix_of_other"] = any(
                normalize_text(a) and normalize_text(b).startswith(normalize_text(a))
                for a in values
                for b in values
                if a != b
            )
        elif predicate == "publication_year":
            years = [int(v) for v in values if v.isdigit()]
            if len(years) >= 2:
                features["year_delta"] = max(years) - min(years)
        cases.append(
            _case(
                category_by_predicate.get(predicate, f"contested_{predicate}"),
                subject_id,
                predicate,
                [graph.public(a) for a in group],
                context={"work_title": graph.first_value(subject_id, "title")},
                features=features,
            )
        )
    return cases


def _affiliation_cases(graph: _Graph) -> list[dict[str, Any]]:
    """Affiliation strings ROR matching could not resolve to one institution."""
    cases = []
    for entity_id, entity in sorted(graph.entities.items()):
        if entity["entity_type"] != "AffiliationString":
            continue
        candidates = graph.values(entity_id, "candidate_institution")
        chosen = [
            a for a in candidates if json.loads(a["evidence_json"] or "{}").get("chosen")
        ]
        if len(chosen) == 1:
            continue
        cases.append(
            _case(
                "affiliation_unresolved",
                entity_id,
                "candidate_institution",
                [graph.public(a) for a in candidates],
                context={"affiliation_string": entity["canonical_name"]},
                features={
                    "candidate_count": len(candidates),
                    "chosen_count": len(chosen),
                    "no_candidate": not candidates,
                },
            )
        )
    return cases


def _citation_temporal_cases(graph: _Graph) -> list[dict[str, Any]]:
    """Works citing a later-dated work (preprint/online-first can explain it)."""
    years: dict[str, set[int]] = defaultdict(set)
    for assertion in graph.assertions:
        if assertion["predicate"] == "publication_year" and assertion["literal_value"]:
            try:
                years[assertion["subject_id"]].add(int(assertion["literal_value"]))
            except ValueError:
                pass
    cases = []
    for assertion in graph.assertions:
        if assertion["predicate"] != "cites" or not assertion["object_id"]:
            continue
        subject_years = years.get(assertion["subject_id"], set())
        object_years = years.get(assertion["object_id"], set())
        if subject_years and object_years and max(subject_years) < min(object_years):
            year_assertions = graph.values(assertion["subject_id"], "publication_year")
            year_assertions += graph.values(assertion["object_id"], "publication_year")
            cases.append(
                _case(
                    "citation_temporal_anomaly",
                    assertion["subject_id"],
                    "cites",
                    [graph.public(assertion)]
                    + [graph.public(a) for a in year_assertions],
                    context={
                        "work_title": graph.first_value(assertion["subject_id"], "title"),
                        "cited_work_title": graph.first_value(
                            assertion["object_id"], "title"
                        ),
                    },
                    features={
                        "subject_years": sorted(subject_years),
                        "cited_years": sorted(object_years),
                    },
                )
            )
    return cases


def _inactive_institution_cases(graph: _Graph) -> list[dict[str, Any]]:
    inactive = {
        a["subject_id"]
        for a in graph.assertions
        if a["predicate"] == "status" and a["literal_value"] == "inactive"
    }
    cases = []
    for assertion in graph.assertions:
        if assertion["predicate"] != "affiliated_with":
            continue
        if assertion["object_id"] not in inactive:
            continue
        status_assertions = graph.values(assertion["object_id"], "status")
        cases.append(
            _case(
                "inactive_institution_affiliation",
                assertion["subject_id"],
                "affiliated_with",
                [graph.public(assertion)]
                + [graph.public(a) for a in status_assertions],
                context={
                    "researcher_name": graph.entities.get(
                        assertion["subject_id"], {}
                    ).get("canonical_name"),
                    "institution_name": graph.entities.get(
                        assertion["object_id"], {}
                    ).get("canonical_name"),
                },
                features={"institution_status": "inactive"},
            )
        )
    return cases


def _ror_wikidata_cases(graph: _Graph) -> list[dict[str, Any]]:
    """ROR vs Wikidata disagreements for institutions linked by same_as."""
    cases = []
    for link in graph.assertions:
        if link["predicate"] != "same_as" or not link["object_id"]:
            continue
        ror_id, wikidata_id = link["subject_id"], link["object_id"]

        ror_names = graph.values(ror_id, "name")
        wikidata_labels = graph.values(wikidata_id, "wikidata_label")
        if ror_names and wikidata_labels:
            ror_name = ror_names[0]["literal_value"] or ""
            wikidata_label = wikidata_labels[0]["literal_value"] or ""
            if normalize_text(ror_name) != normalize_text(wikidata_label):
                cases.append(
                    _case(
                        "institution_name_variant",
                        ror_id,
                        "name",
                        [graph.public(ror_names[0]), graph.public(wikidata_labels[0])],
                        context={"wikidata_id": wikidata_id},
                        features={"name_similarity": _similarity(ror_name, wikidata_label)},
                    )
                )

        established = graph.values(ror_id, "established")
        inception = graph.values(wikidata_id, "inception")
        if established and inception:
            ror_year = (established[0]["literal_value"] or "")[:4]
            wikidata_years = {
                match.group()
                for a in inception
                if (match := re.search(r"\d{4}", a["literal_value"] or ""))
            }
            if ror_year.isdigit() and wikidata_years and ror_year not in wikidata_years:
                cases.append(
                    _case(
                        "institution_inception_conflict",
                        ror_id,
                        "established",
                        [graph.public(established[0])]
                        + [graph.public(a) for a in inception],
                        context={
                            "institution_name": graph.entities.get(ror_id, {}).get(
                                "canonical_name"
                            ),
                            "wikidata_id": wikidata_id,
                        },
                        features={
                            "ror_year": int(ror_year),
                            "wikidata_years": sorted(int(y) for y in wikidata_years),
                        },
                    )
                )
    return cases


def extract_cases(
    database_path: Path, ror_names: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """All natural-conflict cases in the graph, before sampling."""
    graph = _Graph(database_path, ror_names)
    cases = (
        _contested_cases(graph)
        + _affiliation_cases(graph)
        + _citation_temporal_cases(graph)
        + _inactive_institution_cases(graph)
        + _ror_wikidata_cases(graph)
    )
    # One case per (category, subject, predicate); duplicates would mean the
    # same disagreement counted twice.
    seen: dict[str, dict[str, Any]] = {}
    for case in cases:
        seen.setdefault(case["case_id"], case)
    return sorted(seen.values(), key=lambda c: (c["category"], c["case_id"]))


def sample_cases(
    cases: list[dict[str, Any]], cap_per_category: int = DEFAULT_CAP_PER_CATEGORY
) -> list[dict[str, Any]]:
    """Deterministic stratified sample: hash-rank within each category."""
    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in cases:
        by_category[case["category"]].append(case)
    sampled: list[dict[str, Any]] = []
    for category in sorted(by_category):
        ranked = sorted(
            by_category[category],
            key=lambda c: _hash(SEED, "sample", c["case_id"]),
        )
        if category == "work_type_taxonomy":
            # Stratify: taxonomy-equivalent pairs dominate the pool (they are
            # mostly benign), so a plain sample would drown the substantive
            # conflicts adjudication most needs to see. Half/half by design;
            # pool counts in the manifest preserve true prevalence.
            equivalent = [
                c for c in ranked if c["features"].get("taxonomy_equivalent_candidate")
            ]
            substantive = [
                c for c in ranked if not c["features"].get("taxonomy_equivalent_candidate")
            ]
            half = cap_per_category // 2
            chosen = equivalent[:half] + substantive[: cap_per_category - half]
            if len(chosen) < cap_per_category:
                chosen_ids = {c["case_id"] for c in chosen}
                chosen += [c for c in ranked if c["case_id"] not in chosen_ids][
                    : cap_per_category - len(chosen)
                ]
            sampled.extend(chosen)
        else:
            sampled.extend(ranked[:cap_per_category])
    return sorted(sampled, key=lambda c: (c["category"], c["case_id"]))


def build_benchmark(
    database_path: Path,
    output_path: Path,
    manifest_path: Path,
    *,
    cap_per_category: int = DEFAULT_CAP_PER_CATEGORY,
    ror_organizations_path: Path | None = None,
) -> dict[str, Any]:
    ror_names = (
        load_ror_names(ror_organizations_path) if ror_organizations_path else None
    )
    pool = extract_cases(database_path, ror_names)
    sampled = sample_cases(pool, cap_per_category)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(
        json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n" for case in sampled
    )
    output_path.write_text(payload, encoding="utf-8")
    manifest = {
        "benchmark": BENCHMARK_NAME,
        "version": BENCHMARK_VERSION,
        "seed": SEED,
        "labelled": False,
        "adjudication_required": True,
        "cap_per_category": cap_per_category,
        "pool_cases": len(pool),
        "pool_by_category": dict(sorted(Counter(c["category"] for c in pool).items())),
        "cases": len(sampled),
        "cases_by_category": dict(
            sorted(Counter(c["category"] for c in sampled).items())
        ),
        "splits": dict(sorted(Counter(c["split"] for c in sampled).items())),
        "cases_sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "limitations": [
            "Cases are unlabelled natural conflicts, not ground-truth errors.",
            "No repair accuracy may be quoted until human adjudication is complete.",
            "Taxonomy/variant features are triage heuristics, not labels.",
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def validate_adjudication(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Check adjudication labels; unlabelled cases are reported, not hidden."""
    errors: list[str] = []
    labels: Counter[str] = Counter()
    for case in cases:
        adjudication = case.get("adjudication", {})
        label = adjudication.get("label")
        if label is None:
            labels["unlabelled"] += 1
            continue
        if label not in ALLOWED_LABELS:
            errors.append(f"{case['case_id']}: invalid label {label!r}")
            continue
        labels[label] += 1
        if not adjudication.get("adjudicator"):
            errors.append(f"{case['case_id']}: label without adjudicator")
        if label in {"both_wrong", "contested"} and not adjudication.get("rationale"):
            errors.append(f"{case['case_id']}: {label} requires a rationale")
    return {
        "cases": len(cases),
        "labels": dict(sorted(labels.items())),
        "labelled_fraction": (
            (len(cases) - labels["unlabelled"]) / len(cases) if cases else 0.0
        ),
        "errors": errors,
        "valid": not errors,
    }


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float:
    """Inter-annotator agreement for two adjudicators over the same cases."""
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("label lists must be non-empty and equal length")
    observed = sum(a == b for a, b in zip(labels_a, labels_b)) / len(labels_a)
    count_a, count_b = Counter(labels_a), Counter(labels_b)
    expected = sum(
        (count_a[label] / len(labels_a)) * (count_b[label] / len(labels_b))
        for label in set(count_a) | set(count_b)
    )
    if expected == 1.0:
        return 1.0
    return (observed - expected) / (1 - expected)


def score_predictions(
    cases: list[dict[str, Any]], predictions: dict[str, str]
) -> dict[str, Any]:
    """Score predicted labels against adjudication.

    Headline accuracy covers only decisively adjudicated cases
    (first/second/both_acceptable/both_wrong/not_a_conflict). Contested and
    insufficient-evidence cases are counted and reported separately; they are
    never silently scored as model errors. Unlabelled cases are excluded and
    their count is reported so coverage cannot be overstated.
    """
    decisive = {
        "first_correct",
        "second_correct",
        "both_acceptable",
        "both_wrong",
        "not_a_conflict",
    }
    scored = correct = contested = insufficient = unlabelled = missing = 0
    by_category: dict[str, list[bool]] = defaultdict(list)
    for case in cases:
        label = case.get("adjudication", {}).get("label")
        if label is None:
            unlabelled += 1
            continue
        if label == "contested":
            contested += 1
            continue
        if label == "insufficient_evidence":
            insufficient += 1
            continue
        if label not in decisive:
            continue
        prediction = predictions.get(case["case_id"])
        if prediction is None:
            missing += 1
            continue
        scored += 1
        hit = prediction == label
        correct += hit
        by_category[case["category"]].append(hit)
    return {
        "cases": len(cases),
        "scored": scored,
        "accuracy_on_decisive_adjudicated": correct / scored if scored else None,
        "by_category": {
            category: sum(hits) / len(hits)
            for category, hits in sorted(by_category.items())
        },
        "contested_excluded": contested,
        "insufficient_evidence_excluded": insufficient,
        "unlabelled_excluded": unlabelled,
        "missing_predictions": missing,
    }
