"""Expand the snapshot with ROR organizations and affiliation candidates."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from verigraph import __version__
from verigraph.config import load_json
from verigraph.connectors.ror import RORClient, filter_organizations
from verigraph.manifest import file_sha256, validate_manifest

ZENODO_CONCEPT_RECORD = "https://zenodo.org/api/records/6347574"
HEADERS = {"Accept": "application/json", "User-Agent": "VeriGraph/0.1.0"}


def _get_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=300) as response:
        return response.read()


def load_latest_ror_dump() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metadata = _get_json(ZENODO_CONCEPT_RECORD)
    files = metadata.get("files", [])
    candidates = [
        item
        for item in files
        if item.get("key", "").endswith(".zip") and "ror-data" in item.get("key", "")
    ]
    if not candidates:
        raise RuntimeError(f"No ROR data zip in Zenodo record {metadata.get('id')}")
    file_info = candidates[0]
    download_url = file_info["links"]["self"]
    payload = _download(download_url)
    checksum = file_info.get("checksum", "")
    if checksum.startswith("md5:"):
        actual = hashlib.md5(payload).hexdigest()
        if actual != checksum[4:]:
            raise RuntimeError("ROR data dump checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        json_names = [name for name in archive.namelist() if name.endswith(".json")]
        if not json_names:
            raise RuntimeError("ROR data dump zip contains no JSON file")
        records = json.loads(archive.read(json_names[0]))
    return records, {
        "zenodo_record_id": metadata.get("id"),
        "doi": metadata.get("doi"),
        "version": metadata.get("metadata", {}).get("version"),
        "file": file_info.get("key"),
        "checksum": checksum,
        "bytes": len(payload),
    }


def collect_inputs(snapshot_dir: Path) -> tuple[set[str], list[str]]:
    selected = [
        json.loads(line)
        for line in (snapshot_dir / "cohort" / "selected_works.jsonl").open(
            encoding="utf-8"
        )
    ]
    ror_ids: set[str] = set()
    affiliations: set[str] = set()
    for work in selected:
        for authorship in work.get("authorships", []):
            institutions = authorship.get("institutions", [])
            for institution in institutions:
                if institution.get("ror"):
                    ror_ids.add(institution["ror"])
            if not institutions:
                affiliations.update(authorship.get("raw_affiliation_strings", []))
    crossref = [
        json.loads(line)
        for line in (snapshot_dir / "crossref" / "works.jsonl").open(encoding="utf-8")
    ]
    for work in crossref:
        for author in work.get("author", []):
            for affiliation in author.get("affiliation", []):
                if affiliation.get("name"):
                    affiliations.add(affiliation["name"])
    return ror_ids, sorted(affiliations)


def fetch_ror_snapshot(
    *, snapshot_dir: Path, client: RORClient | None = None
) -> dict[str, Any]:
    ror_ids, affiliations = collect_inputs(snapshot_dir)
    dump_records, dump_info = load_latest_ror_dump()
    organizations, missing = filter_organizations(dump_records, ror_ids)

    client = client or RORClient()
    matches = [client.match_affiliation(value) for value in affiliations]

    output_dir = snapshot_dir / "ror"
    output_dir.mkdir(parents=True, exist_ok=True)
    organizations_path = output_dir / "organizations.jsonl"
    with organizations_path.open("w", encoding="utf-8") as handle:
        for record in organizations:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    matches_path = output_dir / "affiliation_matches.jsonl"
    with matches_path.open("w", encoding="utf-8") as handle:
        for record in matches:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    missing_path = output_dir / "missing_ror_ids.json"
    missing_path.write_text(
        json.dumps({"missing_ror_ids": missing}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    manifest_path = snapshot_dir / "manifest.json"
    manifest = load_json(manifest_path)
    retrieved_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    chosen = sum(
        any(candidate["chosen"] for candidate in match["candidates"])
        for match in matches
    )
    for source in manifest["sources"]:
        if source["name"] != "ror":
            continue
        source.update(
            {
                "endpoint_template": "https://api.ror.org/v2/organizations",
                "query": {
                    "organization_records": "filtered from ROR data dump",
                    "data_dump": dump_info,
                    "requested_ror_ids": len(ror_ids),
                    "missing_ror_ids": len(missing),
                    "affiliation_parameter": "affiliation",
                    "affiliation_strings": len(affiliations),
                    "affiliation_strings_with_chosen_candidate": chosen,
                    "chosen_match_policy": "candidate_only_not_ground_truth",
                },
                "retrieved_at_utc": retrieved_at,
                "page_count": client.request_count,
                "request_count": client.request_count,
                "record_count": len(organizations),
                "licence": "CC0-1.0",
                "connector_version": __version__,
                "files": [
                    {
                        "path": "ror/organizations.jsonl",
                        "format": "jsonl",
                        "bytes": organizations_path.stat().st_size,
                        "sha256": file_sha256(organizations_path),
                        "record_count": len(organizations),
                    },
                    {
                        "path": "ror/affiliation_matches.jsonl",
                        "format": "jsonl",
                        "bytes": matches_path.stat().st_size,
                        "sha256": file_sha256(matches_path),
                        "record_count": len(matches),
                    },
                    {
                        "path": "ror/missing_ror_ids.json",
                        "format": "json",
                        "bytes": missing_path.stat().st_size,
                        "sha256": file_sha256(missing_path),
                        "record_count": len(missing),
                    },
                ],
                "failures": [],
            }
        )
    manifest["status"] = "complete"
    manifest.setdefault("notes", []).append(
        f"Step 6.6 ROR: {len(organizations)} organization records for "
        f"{len(ror_ids)} requested IDs; {len(affiliations)} affiliation strings "
        f"matched, {chosen} with a chosen candidate."
    )
    validate_manifest(manifest)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "requested_ror_ids": len(ror_ids),
        "organizations": len(organizations),
        "missing_ror_ids": missing,
        "affiliation_strings": len(affiliations),
        "affiliation_strings_with_chosen_candidate": chosen,
        "affiliation_requests": client.request_count,
        "data_dump": dump_info,
        "manifest_path": str(manifest_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    result = fetch_ror_snapshot(snapshot_dir=Path(args.snapshot_dir))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
