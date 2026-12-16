"""Embedding / ML repair-action baseline with ablations (Step 6.17).

The model predicts the repair *action* (merge / split / replace / reject)
from a corrupted assertion and its work context. A deterministic resolver
then fills in the repair target, so exact-repair accuracy is comparable
with the rule-only and hybrid baselines in :mod:`verigraph.evaluation`.

Leakage discipline (the point of this baseline):

- ``case_type``, ``expected_repair``, ``split`` and ``case_id`` are never
  used as features. ``case_type`` is read only afterwards, for per-type
  error analysis.
- Evidence *type strings* (e.g. ``original_affiliation``) are excluded by
  default because they nearly encode the label; an explicit ablation adds
  them back to quantify that leakage.
- The TF-IDF vocabulary / IDF weights and the classifier are fitted on the
  train split only. Validation and test cases are only transformed/scored.
- Two corruption artefacts are visible in the assertion itself
  (``#duplicate`` id suffix, ``merged_researcher_ids`` field). They are
  isolated in their own feature group so an ablation can remove them.

TF-IDF (word + character n-grams) embeddings feed a nearest-centroid
classifier and a multinomial logistic regression trained by deterministic
full-batch gradient descent (NumPy). No LLM, no network, no pretrained
weights — every number below is reproducible from the benchmark file.
"""

from __future__ import annotations

import json
import math
import re

import numpy as np
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ACTIONS = ("merge", "reject", "replace", "split")

_TOKEN = re.compile(r"[a-z0-9]+")
_YEAR = re.compile(r"^(19|20)\d{2}$")


# --------------------------------------------------------------------------
# Feature extraction
# --------------------------------------------------------------------------

def _text_of(case: dict[str, Any]) -> str:
    work = case.get("work", {})
    corrupted = case.get("corrupted_assertion", {})
    parts = [
        str(work.get("title", "")),
        str(corrupted.get("object_name", "")),
        str(corrupted.get("literal_value", "")),
        " ".join(str(a.get("name", "")) for a in work.get("authors", [])),
        " ".join(str(v.get("name", "")) for v in work.get("venues", [])),
    ]
    return " ".join(parts).lower()


def _id_scheme(entity_id: str) -> str:
    if "openalex.org" in entity_id:
        return "openalex"
    if "ror.org" in entity_id:
        return "ror"
    if entity_id.startswith("venue:"):
        return "venue"
    if entity_id.startswith("researcher:"):
        return "researcher_local"
    return "other"


def structured_features(
    case: dict[str, Any],
    *,
    include_predicate: bool = True,
    include_artefacts: bool = True,
    include_evidence_types: bool = False,
    include_schemes: bool = True,
) -> dict[str, float]:
    """Hand-built features. Never reads case_type / expected_repair."""
    work = case.get("work", {})
    corrupted = case.get("corrupted_assertion", {})
    evidence = case.get("evidence", []) or []
    feats: dict[str, float] = {"bias": 1.0}
    if include_predicate:
        feats[f"predicate={corrupted.get('predicate', 'missing')}"] = 1.0
    object_id = str(corrupted.get("object_id", ""))
    if object_id and include_schemes:
        feats[f"object_scheme={_id_scheme(object_id)}"] = 1.0
    subject_id = str(corrupted.get("subject_id", ""))
    if subject_id and include_schemes:
        feats[f"subject_scheme={_id_scheme(subject_id)}"] = 1.0
    feats["has_object_name"] = float(bool(corrupted.get("object_name")))
    feats["has_literal"] = float(bool(corrupted.get("literal_value")))
    literal = str(corrupted.get("literal_value", ""))
    if _YEAR.match(literal) and work.get("publication_year"):
        feats["literal_year_differs"] = float(
            literal != str(work["publication_year"])
        )
    if "/" in literal or "-" in literal and literal[:2].isdigit():
        feats["literal_looks_like_doi"] = 1.0
    authors = work.get("authors", [])
    feats["n_authors_bucket"] = min(len(authors), 10) / 10.0
    feats["n_venues_bucket"] = min(len(work.get("venues", [])), 5) / 5.0
    feats["work_has_doi"] = float(bool(work.get("doi")))
    object_name = str(corrupted.get("object_name", "")).lower()
    if object_name:
        feats["object_name_matches_author"] = float(
            any(str(a.get("name", "")).lower() == object_name for a in authors)
        )
        feats["object_name_matches_venue"] = float(
            any(
                str(v.get("name", "")).lower() == object_name
                for v in work.get("venues", [])
            )
        )
    feats["evidence_count"] = min(len(evidence), 3) / 3.0
    feats["assertion_evidence_empty"] = float(
        corrupted.get("evidence") == []
    )
    if include_artefacts:
        feats["artefact_duplicate_suffix"] = float(
            object_id.endswith("#duplicate")
        )
        feats["artefact_merged_ids"] = float(
            bool(corrupted.get("merged_researcher_ids"))
        )
    if include_evidence_types:
        for item in evidence:
            if isinstance(item, dict) and item.get("type"):
                feats[f"evidence_type={item['type']}"] = 1.0
    return feats


def _ngrams(text: str) -> list[str]:
    tokens = _TOKEN.findall(text)
    grams = [f"w:{t}" for t in tokens]
    padded = f" {text} "
    for n in (3, 4):
        grams += [f"c{n}:{padded[i:i + n]}" for i in range(len(padded) - n + 1)]
    return grams


class TfidfEmbedder:
    """TF-IDF over word + character n-grams, fitted on train texts only."""

    def __init__(self, max_features: int = 4000, min_df: int = 2) -> None:
        self.max_features = max_features
        self.min_df = min_df
        self.idf: dict[str, float] = {}

    def fit(self, texts: list[str]) -> "TfidfEmbedder":
        df: Counter[str] = Counter()
        for text in texts:
            df.update(set(_ngrams(text)))
        kept = [g for g, c in df.items() if c >= self.min_df]
        kept.sort(key=lambda g: (-df[g], g))
        kept = kept[: self.max_features]
        n = max(len(texts), 1)
        self.idf = {
            g: math.log((1 + n) / (1 + df[g])) + 1.0 for g in kept
        }
        return self

    def transform(self, text: str) -> dict[str, float]:
        counts = Counter(g for g in _ngrams(text) if g in self.idf)
        vec = {
            g: (1.0 + math.log(c)) * self.idf[g] for g, c in counts.items()
        }
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}


# --------------------------------------------------------------------------
# Classifiers
# --------------------------------------------------------------------------

def _densify(vectors, index):
    matrix = np.zeros((len(vectors), len(index)), dtype=np.float64)
    for row, vec in enumerate(vectors):
        for key, value in vec.items():
            col = index.get(key)
            if col is not None:
                matrix[row, col] = value
    return matrix


def _softmax_rows(scores):
    shifted = scores - scores.max(axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / exps.sum(axis=1, keepdims=True)


class CentroidClassifier:
    """Nearest class centroid (cosine) over embedding vectors."""

    def fit(self, vectors, labels):
        self.index = {k: i for i, k in enumerate(sorted({k for v in vectors for k in v}))}
        matrix = _densify(vectors, self.index)
        self.labels = list(ACTIONS)
        centroids = []
        for label in self.labels:
            rows = matrix[[i for i, y in enumerate(labels) if y == label]]
            mean = rows.mean(axis=0) if len(rows) else np.zeros(matrix.shape[1])
            norm = np.linalg.norm(mean) or 1.0
            centroids.append(mean / norm)
        self.centroids = np.vstack(centroids)
        return self

    def predict_proba(self, vec):
        row = _densify([vec], self.index)
        cosine = row @ self.centroids.T
        probs = _softmax_rows(cosine / 0.1)[0]
        return {label: float(probs[i]) for i, label in enumerate(self.labels)}


class LogisticRegression:
    """Multinomial logistic regression, deterministic full-batch GD."""

    def __init__(self, epochs: int = 400, lr: float = 0.8, l2: float = 1e-4):
        self.epochs = epochs
        self.lr = lr
        self.l2 = l2

    def fit(self, vectors, labels):
        self.index = {k: i for i, k in enumerate(sorted({k for v in vectors for k in v}))}
        matrix = _densify(vectors, self.index)
        targets = np.zeros((len(labels), len(ACTIONS)))
        for i, label in enumerate(labels):
            targets[i, ACTIONS.index(label)] = 1.0
        weights = np.zeros((matrix.shape[1], len(ACTIONS)))
        n = max(len(labels), 1)
        for _ in range(self.epochs):
            probs = _softmax_rows(matrix @ weights)
            grad = matrix.T @ (probs - targets) / n + self.l2 * weights
            weights -= self.lr * grad
        self.weights = weights
        return self

    def predict_proba(self, vec):
        row = _densify([vec], self.index)
        probs = _softmax_rows(row @ self.weights)[0]
        return {label: float(probs[i]) for i, label in enumerate(ACTIONS)}


# --------------------------------------------------------------------------
# Deterministic target resolver (ML predicts action only)
# --------------------------------------------------------------------------

def _name_similarity(a: str, b: str) -> float:
    def grams(s: str) -> set[str]:
        s = f" {s.lower()} "
        return {s[i:i + 3] for i in range(len(s) - 2)}
    ga, gb = grams(a), grams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def resolve_target(case: dict[str, Any], action: str) -> dict[str, Any]:
    """Fill the repair target for a predicted action, without case_type."""
    work = case.get("work", {})
    corrupted = case.get("corrupted_assertion", {})
    evidence = case.get("evidence", []) or []
    proposal: dict[str, Any] = {"action": action}
    if action == "merge":
        object_name = str(corrupted.get("object_name", ""))
        authors = [
            a for a in work.get("authors", [])
            if not str(a.get("entity_id", "")).endswith("#duplicate")
        ]
        if authors and object_name:
            best = max(
                authors,
                key=lambda a: _name_similarity(object_name, str(a.get("name", ""))),
            )
            proposal["target_id"] = best["entity_id"]
    elif action == "split":
        proposal["target_ids"] = list(corrupted.get("merged_researcher_ids", []))
    elif action == "replace":
        predicate = corrupted.get("predicate")
        if predicate == "doi":
            doi = work.get("doi") or next(
                (e["doi"] for e in evidence if isinstance(e, dict) and e.get("doi")),
                None,
            )
            proposal["target_value"] = doi
        elif predicate == "publication_year":
            proposal["target_value"] = work.get("publication_year")
        elif predicate == "published_in":
            venues = work.get("venues", [])
            if venues:
                proposal["target_id"] = venues[0]["entity_id"]
        else:  # affiliated_with and anything else: evidence institution
            institution = next(
                (e["institution"] for e in evidence
                 if isinstance(e, dict) and e.get("institution")),
                None,
            )
            if institution:
                proposal["target_id"] = institution["entity_id"]
    return proposal


def _exact(proposal: dict[str, Any], expected: dict[str, Any]) -> bool:
    if proposal["action"] != expected["action"]:
        return False
    return all(
        proposal.get(key) == expected[key]
        for key in ("target_id", "target_ids", "target_value")
        if key in expected
    )


# --------------------------------------------------------------------------
# Experiment runner
# --------------------------------------------------------------------------

CONFIGS: dict[str, dict[str, Any]] = {
    "predicate_only": {"features": "predicate"},
    "structured_only": {"features": "structured"},
    "text_embedding_centroid": {"features": "text", "model": "centroid"},
    "text_only_logreg": {"features": "text"},
    "text_plus_structured": {"features": "both"},
    "text_plus_structured_centroid": {"features": "both", "model": "centroid"},
    "no_predicate": {"features": "both", "include_predicate": False},
    "no_corruption_artefacts": {"features": "both", "include_artefacts": False},
    "hard_no_predicate_artefacts_schemes": {
        "features": "both", "include_predicate": False,
        "include_artefacts": False, "include_schemes": False,
    },
    "with_evidence_types_LEAKAGE_CHECK": {
        "features": "both", "include_evidence_types": True,
    },
}


def _vectors(
    cases: list[dict[str, Any]], config: dict[str, Any], embedder: TfidfEmbedder
) -> list[dict[str, float]]:
    mode = config["features"]
    out = []
    for case in cases:
        vec: dict[str, float] = {}
        if mode in ("text", "both"):
            vec.update({f"t:{k}": v for k, v in embedder.transform(_text_of(case)).items()})
        if mode == "predicate":
            predicate = case.get("corrupted_assertion", {}).get("predicate", "missing")
            vec = {"bias": 1.0, f"predicate={predicate}": 1.0}
        elif mode in ("structured", "both"):
            scale = 2.0 if mode == "both" else 1.0
            for k, v in structured_features(
                case,
                include_predicate=config.get("include_predicate", True),
                include_artefacts=config.get("include_artefacts", True),
                include_evidence_types=config.get("include_evidence_types", False),
                include_schemes=config.get("include_schemes", True),
            ).items():
                vec[f"s:{k}"] = v * scale
        out.append(vec)
    return out


def _score(
    model: Any, cases: list[dict[str, Any]], vectors: list[dict[str, float]],
    *, route_threshold: float = 0.60,
) -> dict[str, Any]:
    action_hits = exact_hits = routed = auto_exact = auto_n = 0
    per_label: dict[str, Counter] = {a: Counter() for a in ACTIONS}
    by_type: dict[str, list[bool]] = defaultdict(list)
    confusion: Counter = Counter()
    for case, vec in zip(cases, vectors):
        probs = model.predict_proba(vec)
        action = max(probs, key=lambda a: probs[a])
        confidence = probs[action]
        proposal = resolve_target(case, action)
        expected = case["expected_repair"]
        exact = _exact(proposal, expected)
        action_hits += action == expected["action"]
        exact_hits += exact
        by_type[case["case_type"]].append(exact)
        confusion[(expected["action"], action)] += 1
        for label in ACTIONS:
            if action == label and expected["action"] == label:
                per_label[label]["tp"] += 1
            elif action == label:
                per_label[label]["fp"] += 1
            elif expected["action"] == label:
                per_label[label]["fn"] += 1
        if confidence < route_threshold:
            routed += 1
        else:
            auto_n += 1
            auto_exact += exact
    n = max(len(cases), 1)
    f1s = []
    for label in ACTIONS:
        c = per_label[label]
        precision = c["tp"] / max(c["tp"] + c["fp"], 1)
        recall = c["tp"] / max(c["tp"] + c["fn"], 1)
        f1s.append(2 * precision * recall / max(precision + recall, 1e-9))
    return {
        "cases": len(cases),
        "action_accuracy": round(action_hits / n, 4),
        "exact_repair_accuracy": round(exact_hits / n, 4),
        "macro_f1_action": round(sum(f1s) / len(f1s), 4),
        "human_routing_rate_at_0.60": round(routed / n, 4),
        "auto_exact_accuracy_at_0.60": round(auto_exact / max(auto_n, 1), 4),
        "by_type_exact": {
            t: round(sum(v) / len(v), 4) for t, v in sorted(by_type.items())
        },
        "confusion_expected_to_predicted": {
            f"{e}->{p}": c for (e, p), c in sorted(confusion.items()) if e != p
        },
    }


def run_experiment(cases: list[dict[str, Any]]) -> dict[str, Any]:
    splits = {
        name: [c for c in cases if c["split"] == name]
        for name in ("train", "validation", "test")
    }
    embedder = TfidfEmbedder().fit([_text_of(c) for c in splits["train"]])
    results: dict[str, Any] = {}
    for name, config in CONFIGS.items():
        train_vecs = _vectors(splits["train"], config, embedder)
        labels = [c["expected_repair"]["action"] for c in splits["train"]]
        model = (
            CentroidClassifier() if config.get("model") == "centroid"
            else LogisticRegression()
        ).fit(train_vecs, labels)
        results[name] = {
            split: _score(model, splits[split], _vectors(splits[split], config, embedder))
            for split in ("validation", "test")
        }
    return {
        "benchmark": "verigraph-controlled-corruption",
        "step": "6.17",
        "protocol": {
            "fit_on": "train split only (TF-IDF vocabulary/IDF + classifier)",
            "reported_on": ["validation", "test"],
            "features_excluded": [
                "case_type", "expected_repair", "split", "case_id",
                "evidence type strings (except leakage-check ablation)",
            ],
            "target_resolution": "deterministic resolver; ML predicts action only",
            "split_sizes": {k: len(v) for k, v in splits.items()},
            "tfidf_vocabulary": len(embedder.idf),
        },
        "configs": results,
        "limitations": [
            "Controlled-corruption benchmark: synthetic corruptions are far "
            "more regular than natural cross-source conflicts; near-ceiling "
            "scores here do not imply real-world repair accuracy.",
            "The predicate alone nearly determines the action in this "
            "benchmark (see predicate_only); text embeddings add little.",
            "Exact-repair accuracy credits the deterministic target "
            "resolver, not the ML model, for target selection.",
            "No natural-conflict labels exist yet, so this baseline is "
            "unevaluated on the Step 6.16 benchmark.",
        ],
    }


def run_file(cases_path: Path, output_path: Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in cases_path.open(encoding="utf-8")]
    results = run_experiment(cases)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return results
