"""Build a reproducible OpenAlex candidate snapshot and manifest."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from verigraph import __version__
from verigraph.config import load_json
from verigraph.connectors.openalex import OpenAlexClient, OpenAlexError, build_filter
from verigraph.manifest import canonical_json_sha256, file_sha256, validate_manifest


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso_z(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")


def _empty_source(name: str, endpoint: str, licence: str, retrieved_at: str) -> dict[str, Any]:
    return {
        "name": name,
        "endpoint_template": endpoint,
        "query": {"status": "not_fetched_in_step_6_3"},
        "retrieved_at_utc": retrieved_at,
        "page_count": 0,
        "request_count": 0,
        "record_count": 0,
        "licence": licence,
        "connector_version": __version__,
        "files": [],
        "failures": [],
    }


def build_openalex_snapshot(
    *,
    config_path: Path,
    output_root: Path,
    api_key: str | None,
    candidate_cap_override: int | None = None,
    client: OpenAlexClient | None = None,
    now: datetime | None = None,
) -> tuple[Path, dict[str, Any]]:
    config = load_json(config_path)
    started = now or _utc_now()
    snapshot_id = f"verigraph-phase-a-{started.strftime('%Y%m%dT%H%M%SZ')}"
    snapshot_dir = output_root / snapshot_id
    openalex_dir = snapshot_dir / "openalex"
    openalex_dir.mkdir(parents=True, exist_ok=False)

    client = client or OpenAlexClient(config, api_key=api_key)
    files: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    total_records = 0
    total_pages = 0
    strata_summary: list[dict[str, Any]] = []

    for stratum in config["strata"]:
        cap = candidate_cap_override or int(stratum["candidate_cap"])
        try:
            records, pages = client.fetch_candidates(
                search=stratum["openalex_search"], candidate_cap=cap
            )
        except OpenAlexError as exc:
            failures.append(
                {
                    "stratum": stratum["id"],
                    "type": "openalex_error",
                    "status": exc.status,
                    "message": str(exc),
                }
            )
            strata_summary.append(
                {"id": stratum["id"], "candidate_cap": cap, "records": 0, "pages": 0}
            )
            continue

        path = openalex_dir / f"{stratum['id']}.jsonl"
        _write_jsonl(path, records)
        total_records += len(records)
        total_pages += pages
        strata_summary.append(
            {
                "id": stratum["id"],
                "candidate_cap": cap,
                "records": len(records),
                "pages": pages,
            }
        )
        files.append(
            {
                "path": str(path.relative_to(snapshot_dir)),
                "format": "jsonl",
                "bytes": path.stat().st_size,
                "sha256": file_sha256(path),
                "record_count": len(records),
            }
        )

    retrieved_at = _iso_z(_utc_now())
    if failures and total_records == 0:
        status = "failed"
    elif failures:
        status = "partial"
    else:
        status = "partial"  # Crossref/ROR are later steps.

    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "snapshot_id": snapshot_id,
        "created_at_utc": _iso_z(started),
        "cohort_config": str(config_path),
        "cohort_config_sha256": canonical_json_sha256(config),
        "git_commit": None,
        "status": status,
        "notes": [
            "Step 6.3 OpenAlex candidate snapshot only.",
            "Crossref and ROR expansion are later steps.",
            f"Strata summary: {json.dumps(strata_summary, sort_keys=True)}",
        ],
        "sources": [
            {
                "name": "openalex",
                "endpoint_template": config["openalex"]["endpoint"],
                "query": {
                    "filter": build_filter(config),
                    "select": config["openalex"]["select"],
                    "strata": [
                        {
                            "id": item["id"],
                            "search": item["openalex_search"],
                            "candidate_cap": candidate_cap_override
                            or item["candidate_cap"],
                        }
                        for item in config["strata"]
                    ],
                    "pagination": "cursor",
                    "api_key": "<redacted>" if api_key else None,
                },
                "retrieved_at_utc": retrieved_at,
                "page_count": total_pages,
                "request_count": client.request_count,
                "record_count": total_records,
                "licence": "CC0",
                "connector_version": __version__,
                "files": files,
                "failures": failures,
            },
            _empty_source(
                "crossref",
                config["crossref"]["endpoint_template"],
                "bibliographic_metadata_reusable_abstracts_excluded",
                retrieved_at,
            ),
            _empty_source(
                "ror",
                config["ror"]["organization_endpoint_template"],
                "CC0",
                retrieved_at,
            ),
        ],
    }
    validate_manifest(manifest)
    manifest_path = snapshot_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest_path, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/cohort_query.json")
    parser.add_argument("--output-root", default="data/snapshots")
    parser.add_argument("--candidate-cap", type=int, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the planned requests without contacting OpenAlex.",
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    config = load_json(config_path)
    if args.dry_run:
        print(
            json.dumps(
                {
                    "endpoint": config["openalex"]["endpoint"],
                    "filter": build_filter(config),
                    "strata": config["strata"],
                    "api_key_configured": bool(os.getenv("OPENALEX_API_KEY")),
                },
                indent=2,
            )
        )
        return 0

    manifest_path, manifest = build_openalex_snapshot(
        config_path=config_path,
        output_root=Path(args.output_root),
        api_key=os.getenv("OPENALEX_API_KEY"),
        candidate_cap_override=args.candidate_cap,
    )
    print(f"Manifest: {manifest_path}")
    print(f"Status: {manifest['status']}")
    print(f"OpenAlex records: {manifest['sources'][0]['record_count']}")
    return 0 if manifest["status"] != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
