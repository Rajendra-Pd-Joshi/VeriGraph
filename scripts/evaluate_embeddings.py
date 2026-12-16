#!/usr/bin/env python3
"""Evaluate Step 6.30 lexical embeddings and profile graph population.

Usage:
  PYTHONPATH=src python scripts/evaluate_embeddings.py \
    --database data/snapshots/<snapshot>/graph/verigraph.sqlite
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from verigraph.embeddings import (  # noqa: E402
    embedding_manifest,
    embedding_rows,
    evaluate_retrieval,
)


def _profile(results: dict, manifest: dict) -> str:
    natural = results["tasks"]["natural_variant"]["test"]
    transformed = results["tasks"]["transformed_exact"]["test"]

    def row(label: str, values: dict) -> str:
        return (
            f"| {label} | {values['queries']} | "
            f"{values['recall_at_1']:.3f} | {values['recall_at_5']:.3f} | "
            f"{values['recall_at_10']:.3f} | {values['mrr']:.3f} | "
            f"{values['median_rank']:.1f} |"
        )

    limitations = "\n".join(f"- {item}" for item in results["limitations"])
    return f"""# Lexical embedding / candidate-retrieval profile (Step 6.30)

Step 6.30 wires a deterministic local encoder into the existing
384-dimension `entity_embeddings` contract. The model is
`{results['model']}`: signed feature hashing of word unigrams/bigrams and
character 3–5-grams. It is **not** a pretrained semantic embedding model
and needs no external credential.

## Graph population profile

- Named entities encoded: **{manifest['rows']:,}**
- Dimension: **{manifest['dimension']}**
- Deterministic row/vector manifest SHA-256: `{manifest['sha256']}`
- Encoded text: entity type + canonical name only; IDs and identifiers are
  excluded to prevent label leakage.

The population path is exercised here as a deterministic dry-run/manifest.
Writing rows to PostgreSQL is Step 6.31 and is only claimed if a live
database run actually verifies it.

## Retrieval evaluation

Candidate pool: **{results['candidate_pool_entities']:,}** entities from
**{results['components']:,}** non-contested Step 6.24 merge-proposal
components. Each query removes its own entity; relevant items are other
entities in the same strong-identifier component. Components are split
deterministically 60/20/20. Headline rows below are the test split.

### Natural variant names

| Method | Queries | Recall@1 | Recall@5 | Recall@10 | MRR | Median rank |
|---|---:|---:|---:|---:|---:|---:|
{row('Lexical hash 384', natural['lexical_hash_384'])}
{row('Token Jaccard', natural['token_jaccard'])}
{row('Char-trigram Jaccard', natural['char_trigram_jaccard'])}

### Transformed exact names (synthetic perturbation)

| Method | Queries | Recall@1 | Recall@5 | Recall@10 | MRR | Median rank |
|---|---:|---:|---:|---:|---:|---:|
{row('Lexical hash 384', transformed['lexical_hash_384'])}
{row('Token Jaccard', transformed['token_jaccard'])}
{row('Char-trigram Jaccard', transformed['char_trigram_jaccard'])}

## Interpretation

The useful claim is narrow: a reproducible local lexical vector can rank
likely duplicate/variant entities for human review and can populate the
pgvector schema without credentials. It does not establish semantic
understanding, full-graph recall, or merge correctness.

## Limitations

{limitations}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument(
        "--entity-resolution",
        type=Path,
        default=ROOT / "reports" / "entity_resolution_results.json",
    )
    args = parser.parse_args()

    proposals = json.loads(args.entity_resolution.read_text(encoding="utf-8"))[
        "proposals"
    ]
    results = evaluate_retrieval(proposals)
    rows = embedding_rows(args.database)
    manifest = embedding_manifest(rows)
    results["graph_population"] = manifest
    results["database"] = str(args.database)

    output = ROOT / "reports" / "embedding_results.json"
    output.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    profile = ROOT / "reports" / "EMBEDDING_PROFILE.md"
    profile.write_text(_profile(results, manifest), encoding="utf-8")
    print(
        json.dumps(
            {
                "model": results["model"],
                "candidate_pool_entities": results["candidate_pool_entities"],
                "graph_rows": manifest["rows"],
                "natural_variant_test": results["tasks"]["natural_variant"]["test"],
                "transformed_exact_test": results["tasks"]["transformed_exact"]["test"],
                "results_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
