"""Deterministic Phase A cohort profiling and selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from verigraph.config import load_json
from verigraph.manifest import file_sha256


def has_institution(record: dict[str, Any]) -> bool:
    return any(
        authorship.get("institutions")
        for authorship in record.get("authorships", [])
    )


def is_eligible(record: dict[str, Any], config: dict[str, Any]) -> bool:
    years = config["publication_years"]
    return bool(
        (record.get("title") or record.get("display_name"))
        and record.get("authorships")
        and years["from"] <= int(record.get("publication_year", 0)) <= years["to"]
        and record.get("type") in config["work_types"]
        and not record.get("is_retracted", False)
    )


def rank_key(seed: str, record: dict[str, Any]) -> str:
    return hashlib.sha256(f"{seed}:{record['id']}".encode()).hexdigest()


def allocate_quotas(bucket_sizes: dict[Any, int], total: int) -> dict[Any, int]:
    """Allocate by sqrt(bucket size), capped by availability.

    Square-root weighting preserves year/type diversity without forcing rare
    buckets to the same size as dominant buckets.
    """
    if total > sum(bucket_sizes.values()):
        raise ValueError("Quota exceeds available records")
    quotas = {key: 0 for key in bucket_sizes}
    remaining = total
    active = {key for key, size in bucket_sizes.items() if size > 0}
    while remaining and active:
        weights = {key: math.sqrt(bucket_sizes[key]) for key in active}
        weight_total = sum(weights.values())
        proposed = {
            key: min(
                bucket_sizes[key] - quotas[key],
                int(remaining * weights[key] / weight_total),
            )
            for key in active
        }
        assigned = sum(proposed.values())
        if assigned == 0:
            # Give one slot to the largest fractional remainder.
            key = max(
                active,
                key=lambda item: (
                    remaining * weights[item] / weight_total,
                    str(item),
                ),
            )
            proposed[key] = 1
            assigned = 1
        for key, amount in proposed.items():
            quotas[key] += amount
        remaining -= assigned
        active = {
            key for key in active if quotas[key] < bucket_sizes[key]
        }
    if remaining:
        raise ValueError("Could not allocate selection quota")
    return quotas


def select_stratum(
    records: list[dict[str, Any]],
    *,
    config: dict[str, Any],
    target: int,
    excluded_ids: set[str],
) -> list[dict[str, Any]]:
    eligible = [
        record
        for record in records
        if record.get("id") not in excluded_ids and is_eligible(record, config)
    ]
    groups = {
        True: [record for record in eligible if record.get("doi")],
        False: [record for record in eligible if not record.get("doi")],
    }
    # Locked rule is 80/20 when the candidate pool permits. If a stratum has
    # fewer eligible no-DOI works, fill the shortfall with DOI works and let
    # the selection report show the actual mix.
    no_doi_target = min(target - round(target * 0.8), len(groups[False]))
    quotas = {True: target - no_doi_target, False: no_doi_target}
    selected: list[dict[str, Any]] = []

    for has_doi in (True, False):
        buckets: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
        for record in groups[has_doi]:
            buckets[(int(record["publication_year"]), str(record["type"]))].append(record)
        for bucket in buckets.values():
            bucket.sort(
                key=lambda record: (
                    not has_institution(record),
                    rank_key(config["seed"], record),
                )
            )
        allocation = allocate_quotas(
            {key: len(value) for key, value in buckets.items()}, quotas[has_doi]
        )
        for key in sorted(allocation):
            selected.extend(buckets[key][: allocation[key]])

    selected.sort(key=lambda record: rank_key(config["seed"], record))
    return selected


def profile_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "records": len(records),
        "unique_openalex_ids": len({record["id"] for record in records}),
        "with_doi": sum(bool(record.get("doi")) for record in records),
        "with_institution": sum(has_institution(record) for record in records),
        "with_ror_institution": sum(
            any(
                institution.get("ror")
                for authorship in record.get("authorships", [])
                for institution in authorship.get("institutions", [])
            )
            for record in records
        ),
        "years": dict(sorted(Counter(str(r["publication_year"]) for r in records).items())),
        "types": dict(sorted(Counter(str(r["type"]) for r in records).items())),
        "authorships": sum(len(r.get("authorships", [])) for r in records),
    }


def select_cohort(
    *, config_path: Path, snapshot_dir: Path, output_dir: Path
) -> dict[str, Any]:
    config = load_json(config_path)
    selected_ids: set[str] = set()
    selected_records: list[dict[str, Any]] = []
    candidate_profile: dict[str, Any] = {}
    selected_profile: dict[str, Any] = {}

    for stratum in config["strata"]:
        path = snapshot_dir / "openalex" / f"{stratum['id']}.jsonl"
        records = [json.loads(line) for line in path.open(encoding="utf-8")]
        candidate_profile[stratum["id"]] = profile_records(records)
        chosen = select_stratum(
            records,
            config=config,
            target=int(stratum["target_works"]),
            excluded_ids=selected_ids,
        )
        if len(chosen) != int(stratum["target_works"]):
            raise ValueError(f"Selection shortfall in {stratum['id']}")
        selected_ids.update(record["id"] for record in chosen)
        selected_profile[stratum["id"]] = profile_records(chosen)
        for record in chosen:
            enriched = dict(record)
            enriched["_verigraph"] = {
                "stratum": stratum["id"],
                "selection_rank": rank_key(config["seed"], record),
                "snapshot_id": snapshot_dir.name,
            }
            selected_records.append(enriched)

    output_dir.mkdir(parents=True, exist_ok=True)
    selected_path = output_dir / "selected_works.jsonl"
    with selected_path.open("w", encoding="utf-8") as handle:
        for record in selected_records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    report = {
        "snapshot_id": snapshot_dir.name,
        "seed": config["seed"],
        "target_works": config["target_works"],
        "selected_works": len(selected_records),
        "unique_selected_ids": len(selected_ids),
        "candidate_profile": candidate_profile,
        "selected_profile": selected_profile,
        "selected_file": str(selected_path),
        "selected_file_sha256": file_sha256(selected_path),
        "selection_rule": {
            "per_stratum": 300,
            "doi_per_stratum": "240 target; more only if no-DOI pool is short",
            "no_doi_per_stratum": "60 target when eligible pool permits",
            "bucketing": "publication_year x work_type",
            "bucket_allocation": "square-root weighted by eligible bucket size",
            "within_bucket": "institution-bearing first, then sha256(seed:openalex_id)",
            "cross_stratum_duplicates": "excluded after first selection",
        },
    }
    (output_dir / "selection_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/cohort_query.json")
    parser.add_argument("--snapshot-dir", required=True)
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    snapshot_dir = Path(args.snapshot_dir)
    output_dir = Path(args.output_dir) if args.output_dir else snapshot_dir / "cohort"
    report = select_cohort(
        config_path=Path(args.config),
        snapshot_dir=snapshot_dir,
        output_dir=output_dir,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
