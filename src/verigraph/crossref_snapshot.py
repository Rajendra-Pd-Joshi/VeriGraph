"""Fetch Crossref metadata for selected DOI works and update the manifest."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from verigraph import __version__
from verigraph.config import load_json
from verigraph.connectors.crossref import CrossrefClient
from verigraph.manifest import file_sha256, validate_manifest


def fetch_crossref_snapshot(
    *,
    config_path: Path,
    snapshot_dir: Path,
    mailto: str | None,
    client: CrossrefClient | None = None,
) -> dict[str, Any]:
    config = load_json(config_path)
    selected_path = snapshot_dir / "cohort" / "selected_works.jsonl"
    selected = [json.loads(line) for line in selected_path.open(encoding="utf-8")]
    dois = [str(record["doi"]) for record in selected if record.get("doi")]

    client = client or CrossrefClient(config, mailto=mailto)
    records, missing = client.fetch_dois(dois)

    output_dir = snapshot_dir / "crossref"
    output_dir.mkdir(parents=True, exist_ok=True)
    works_path = output_dir / "works.jsonl"
    with works_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    missing_path = output_dir / "missing_dois.json"
    missing_path.write_text(
        json.dumps({"missing_dois": missing}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    manifest_path = snapshot_dir / "manifest.json"
    manifest = load_json(manifest_path)
    retrieved_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for source in manifest["sources"]:
        if source["name"] != "crossref":
            continue
        source.update(
            {
                "endpoint_template": "https://api.crossref.org/works",
                "query": {
                    "filter": "doi:<batch of up to 50 selected DOIs>",
                    "select": config["crossref"]["select"],
                    "exclude_fields": ["abstract"],
                    "batch_size": 50,
                    "requested_dois": len(dois),
                    "missing_dois": len(missing),
                    "mailto": "<redacted>" if mailto else None,
                },
                "retrieved_at_utc": retrieved_at,
                "page_count": client.request_count,
                "request_count": client.request_count,
                "record_count": len(records),
                "licence": "bibliographic_metadata_reusable_abstracts_excluded",
                "connector_version": __version__,
                "files": [
                    {
                        "path": "crossref/works.jsonl",
                        "format": "jsonl",
                        "bytes": works_path.stat().st_size,
                        "sha256": file_sha256(works_path),
                        "record_count": len(records),
                    },
                    {
                        "path": "crossref/missing_dois.json",
                        "format": "json",
                        "bytes": missing_path.stat().st_size,
                        "sha256": file_sha256(missing_path),
                        "record_count": len(missing),
                    },
                ],
                "failures": [],
            }
        )
    manifest["status"] = "partial"  # ROR expansion remains.
    manifest.setdefault("notes", []).append(
        f"Step 6.5 Crossref: requested {len(dois)} DOIs, "
        f"received {len(records)} records, {len(missing)} missing."
    )
    validate_manifest(manifest)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "requested_dois": len(dois),
        "records": len(records),
        "missing_dois": missing,
        "requests": client.request_count,
        "works_path": str(works_path),
        "manifest_path": str(manifest_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/cohort_query.json")
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    result = fetch_crossref_snapshot(
        config_path=Path(args.config),
        snapshot_dir=Path(args.snapshot_dir),
        mailto=os.getenv("CROSSREF_MAILTO"),
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
