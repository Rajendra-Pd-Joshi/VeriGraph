"""Deterministic local lexical embeddings and candidate retrieval (Step 6.30).

The encoder is deliberately named for what it is: a signed feature-hashing
projection of word and character n-grams into the existing 384-dimension
pgvector contract.  It is **not** a pretrained semantic model, uses no
external service or credential, and has no fitted parameters.  Identifiers
and entity IDs are excluded from the encoded text so retrieval evaluation
cannot leak the strong identifiers that created the silver labels.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Sequence

import numpy as np

EMBEDDING_DIMENSION = 384
MODEL_NAME = "verigraph-lexical-hash-384-v1"
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_text(text: str) -> str:
    """Unicode-fold text for lexical matching without changing stored data."""
    folded = unicodedata.normalize("NFKD", text or "")
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return " ".join(_TOKEN_RE.findall(folded.casefold()))


def tokens(text: str) -> list[str]:
    return normalize_text(text).split()


def entity_text(entity_type: str, canonical_name: str) -> str:
    """Canonical text encoded for an entity.

    Only type and display name are used.  IDs/identifiers are excluded:
    they are resolution evidence, not text similarity, and including them
    would leak labels in candidate-retrieval evaluation.
    """
    return f"{entity_type.strip()} | {canonical_name.strip()}"


def _features(text: str) -> Counter[str]:
    # The type prefix is a weak feature; the name carries the signal.
    if " | " in text:
        entity_type, name = text.split(" | ", 1)
    else:
        entity_type, name = "", text
    words = tokens(name)
    features: Counter[str] = Counter()
    if entity_type:
        features[f"type:{normalize_text(entity_type)}"] += 0.25
    for word in words:
        features[f"w:{word}"] += 2.0
        padded = f"^{word}$"
        for size in (3, 4, 5):
            if len(padded) >= size:
                for start in range(len(padded) - size + 1):
                    features[f"c{size}:{padded[start:start + size]}"] += 0.35
    for left, right in zip(words, words[1:]):
        features[f"b:{left}_{right}"] += 1.25
    if words:
        features[f"initials:{''.join(word[0] for word in words)}"] += 0.5
        features[f"last:{words[-1]}"] += 1.0
    return features


def encode_text(text: str, dimension: int = EMBEDDING_DIMENSION) -> list[float]:
    """Encode text as a deterministic L2-normalised signed-hash vector."""
    if dimension <= 0:
        raise ValueError("embedding dimension must be positive")
    vector = [0.0] * dimension
    for feature, weight in _features(text).items():
        digest = hashlib.sha256(feature.encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], "big") % dimension
        sign = 1.0 if digest[8] & 1 else -1.0
        vector[index] += sign * weight * (1.0 + math.log1p(weight))
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        raise ValueError("cannot encode empty entity text")
    return [value / norm for value in vector]


def encode_entity(entity_type: str, canonical_name: str) -> list[float]:
    return encode_text(entity_text(entity_type, canonical_name))


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("cosine vectors must have the same dimension")
    return float(sum(a * b for a, b in zip(left, right)))


def source_text_sha256(entity_type: str, canonical_name: str) -> str:
    return hashlib.sha256(entity_text(entity_type, canonical_name).encode()).hexdigest()


def embedding_rows(db_path: Path) -> list[dict[str, Any]]:
    """Rows matching ``entity_embeddings`` for every named graph entity."""
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT entity_id, entity_type, canonical_name FROM entities "
            "WHERE canonical_name IS NOT NULL AND trim(canonical_name) <> '' "
            "ORDER BY entity_id"
        ).fetchall()
    finally:
        connection.close()
    return [
        {
            "entity_id": entity_id,
            "model": MODEL_NAME,
            "source_text_sha256": source_text_sha256(entity_type, name),
            "embedding": encode_entity(entity_type, name),
        }
        for entity_id, entity_type, name in rows
        if tokens(name)
    ]


def embedding_manifest(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    materialised = list(rows)
    digest = hashlib.sha256()
    for row in materialised:
        digest.update(row["entity_id"].encode())
        digest.update(b"\0")
        digest.update(row["source_text_sha256"].encode())
        digest.update(b"\0")
        digest.update(
            json.dumps([round(v, 12) for v in row["embedding"]]).encode()
        )
        digest.update(b"\n")
    return {
        "model": MODEL_NAME,
        "dimension": EMBEDDING_DIMENSION,
        "rows": len(materialised),
        "sha256": digest.hexdigest(),
        "encoder": "signed feature hashing of word unigrams/bigrams and character 3-5-grams",
        "pretrained": False,
        "external_credentials_required": False,
    }


def _split(component_key: str) -> str:
    bucket = int(hashlib.sha256(component_key.encode()).hexdigest()[:8], 16) % 10
    return "train" if bucket < 6 else "validation" if bucket < 8 else "test"


def _transform_exact_name(name: str, seed: str) -> str:
    words = tokens(name)
    if len(words) < 2:
        return name
    mode = int(hashlib.sha256(seed.encode()).hexdigest()[:2], 16) % 3
    if mode == 0:
        return f"{words[0][0]} {' '.join(words[1:])}"
    if mode == 1 and len(words) > 2:
        return " ".join([words[0], words[-1]])
    return f"{words[-1]} {words[0]}"


def _ranked_ids(scores: dict[str, float], excluded: str) -> list[str]:
    return [
        entity_id
        for entity_id, _ in sorted(
            ((entity_id, score) for entity_id, score in scores.items()
             if entity_id != excluded),
            key=lambda item: (-item[1], item[0]),
        )
    ]


def _metrics(ranks: list[int]) -> dict[str, Any]:
    if not ranks:
        return {"queries": 0}
    return {
        "queries": len(ranks),
        "recall_at_1": sum(rank <= 1 for rank in ranks) / len(ranks),
        "recall_at_5": sum(rank <= 5 for rank in ranks) / len(ranks),
        "recall_at_10": sum(rank <= 10 for rank in ranks) / len(ranks),
        "mrr": sum(1.0 / rank for rank in ranks) / len(ranks),
        "median_rank": float(median(ranks)),
        "mean_rank": sum(ranks) / len(ranks),
    }


def evaluate_retrieval(proposals: list[dict[str, Any]]) -> dict[str, Any]:
    """Leave-one-entity-out retrieval over silver-labelled components.

    Candidate pool: every entity in a non-contested merge-proposal
    component.  Query entity is removed.  Relevant items are the other
    entities in its strong-identifier component.  Natural variant-name
    components and deterministically transformed exact-name components are
    reported separately; contested identities are excluded because their
    shared identifier may join different people/venues.
    """
    components = [
        p for p in proposals
        if p.get("tier") in {"merge_proposal", "merge_proposal_variant_name"}
        and len(p.get("entity_ids", [])) == len(p.get("names", []))
        and len(p.get("entity_ids", [])) >= 2
        and all(isinstance(name, str) and name.strip() for name in p.get("names", []))
    ]
    candidates: dict[str, dict[str, str]] = {}
    for component in components:
        entity_type = component["entity_types"][0]
        for entity_id, name in zip(component["entity_ids"], component["names"]):
            candidates[entity_id] = {"entity_type": entity_type, "name": name}

    candidate_ids = sorted(candidates)
    candidate_index = {entity_id: i for i, entity_id in enumerate(candidate_ids)}
    matrix = np.asarray(
        [encode_entity(candidates[e]["entity_type"], candidates[e]["name"])
         for e in candidate_ids],
        dtype=np.float64,
    )
    token_sets = [set(tokens(candidates[e]["name"])) for e in candidate_ids]
    char_sets = [
        {
            f"^{word}$"[i:i + 3]
            for word in tokens(candidates[e]["name"])
            for i in range(max(0, len(word) - 1))
        }
        for e in candidate_ids
    ]

    candidate_id_array = np.asarray(candidate_ids)

    def first_relevant_rank(scores: np.ndarray, query_id: str,
                            relevant: set[str]) -> int:
        relevant_sorted = sorted(
            relevant, key=lambda entity_id: (-scores[candidate_index[entity_id]], entity_id)
        )
        first = relevant_sorted[0]
        first_score = scores[candidate_index[first]]
        excluded = np.zeros(len(candidate_ids), dtype=bool)
        excluded[candidate_index[query_id]] = True
        for entity_id in relevant:
            excluded[candidate_index[entity_id]] = True
        before = np.count_nonzero(
            ~excluded
            & ((scores > first_score)
               | ((scores == first_score) & (candidate_id_array < first)))
        )
        return int(before + 1)

    def sparse_jaccard(query_features: set[str], candidate_features: list[set[str]],
                       inverted: dict[str, list[int]], lengths: np.ndarray) -> np.ndarray:
        intersections = np.zeros(len(candidate_features), dtype=np.float64)
        for feature in query_features:
            indices = inverted.get(feature)
            if indices:
                intersections[indices] += 1.0
        unions = len(query_features) + lengths - intersections
        return np.divide(
            intersections, unions, out=np.zeros_like(intersections), where=unions > 0
        )

    def inverted_index(feature_sets: list[set[str]]) -> dict[str, list[int]]:
        index: dict[str, list[int]] = defaultdict(list)
        for i, values in enumerate(feature_sets):
            for value in values:
                index[value].append(i)
        return dict(index)

    token_index = inverted_index(token_sets)
    char_index = inverted_index(char_sets)
    token_lengths = np.asarray([len(values) for values in token_sets], dtype=np.float64)
    char_lengths = np.asarray([len(values) for values in char_sets], dtype=np.float64)

    methods = ("lexical_hash_384", "token_jaccard", "char_trigram_jaccard")
    ranks: dict[str, dict[str, dict[str, list[int]]]] = {
        task: {split: {method: [] for method in methods}
               for split in ("train", "validation", "test", "all")}
        for task in ("natural_variant", "transformed_exact")
    }
    by_type: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: {method: [] for method in methods}
    )
    query_counts: Counter[str] = Counter()

    for component in components:
        task = (
            "natural_variant"
            if component["name_compatibility"] == "variant"
            else "transformed_exact"
        )
        component_key = "|".join(sorted(component["entity_ids"]))
        split = _split(component_key)
        entity_type = component["entity_types"][0]
        for query_id, query_name in zip(component["entity_ids"], component["names"]):
            relevant = set(component["entity_ids"]) - {query_id}
            if not relevant:
                continue
            effective_name = (
                query_name if task == "natural_variant"
                else _transform_exact_name(query_name, query_id)
            )
            query_vector = np.asarray(
                encode_entity(entity_type, effective_name), dtype=np.float64
            )
            query_tokens = set(tokens(effective_name))
            query_chars = {
                f"^{word}$"[i:i + 3]
                for word in tokens(effective_name)
                for i in range(max(0, len(word) - 1))
            }
            token_scores = sparse_jaccard(
                query_tokens, token_sets, token_index, token_lengths
            )
            char_scores = sparse_jaccard(
                query_chars, char_sets, char_index, char_lengths
            )
            scores = {
                "lexical_hash_384": matrix @ query_vector,
                "token_jaccard": token_scores,
                "char_trigram_jaccard": char_scores,
            }
            query_counts[task] += 1
            query_counts[f"{task}:{split}"] += 1
            for method in methods:
                rank = first_relevant_rank(scores[method], query_id, relevant)
                ranks[task][split][method].append(rank)
                ranks[task]["all"][method].append(rank)
                if split == "test":
                    by_type[f"{task}:{entity_type}"][method].append(rank)

    return {
        "evaluation": "verigraph-lexical-candidate-retrieval",
        "version": "0.1.0",
        "model": MODEL_NAME,
        "dimension": EMBEDDING_DIMENSION,
        "candidate_pool_entities": len(candidates),
        "components": len(components),
        "excluded_contested_components": sum(
            1 for p in proposals if p.get("tier") == "contested_identity"
        ),
        "queries": dict(sorted(query_counts.items())),
        "split_policy": "deterministic SHA-256 component split 60/20/20; encoder has no fitted parameters",
        "tasks": {
            task: {
                split: {method: _metrics(values) for method, values in methods_.items()}
                for split, methods_ in splits.items()
            }
            for task, splits in ranks.items()
        },
        "test_by_entity_type": {
            key: {method: _metrics(values) for method, values in methods_.items()}
            for key, methods_ in sorted(by_type.items())
        },
        "leakage_controls": [
            "Entity IDs and strong identifiers are excluded from encoded/query text.",
            "Query entity is removed from its candidate pool (leave-one-entity-out).",
            "Components are split as units; no component appears in multiple splits.",
            "Exact-name components are transformed before querying and reported separately from natural variants.",
            "Contested shared-identifier components are excluded.",
        ],
        "limitations": [
            "Silver labels come from shared strong identifiers in Step 6.24 merge proposals, not human adjudication; proposals remain unapplied.",
            "The encoder is lexical feature hashing, not a pretrained semantic embedding model; synonyms and cross-language aliases are only captured when surface forms overlap.",
            "Candidate pool is limited to entities already in merge-proposal components, so Recall@k is not full-graph candidate-generation recall.",
            "Transformed exact-name queries are synthetic perturbations, reported separately and not treated as natural alias evidence.",
            "Hash collisions at 384 dimensions can create false similarity; scores are ranking signals for review, not merge decisions.",
        ],
    }
