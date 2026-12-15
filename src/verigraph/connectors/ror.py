"""ROR data-dump filtering and affiliation matching."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

Transport = Callable[[str, dict[str, str]], dict[str, Any]]


class RORError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def urllib_transport(url: str, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RORError(f"ROR returned HTTP {exc.code}: {detail}", status=exc.code) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RORError(f"ROR request failed: {exc}") from exc


def normalize_ror_id(value: str) -> str:
    return value.strip().rstrip("/").split("/")[-1].lower()


def filter_organizations(
    records: list[dict[str, Any]], ror_ids: set[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    wanted = {normalize_ror_id(ror_id) for ror_id in ror_ids}
    found: dict[str, dict[str, Any]] = {}
    for record in records:
        ror_id = normalize_ror_id(str(record.get("id", "")))
        if ror_id in wanted:
            found[ror_id] = record
    return [found[key] for key in sorted(found)], sorted(wanted - found.keys())


class RORClient:
    """Affiliation matcher paced below 2,000 requests per five minutes."""

    def __init__(
        self,
        *,
        transport: Transport = urllib_transport,
        delay_seconds: float = 0.16,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.transport = transport
        self.delay_seconds = delay_seconds
        self.sleep = sleep
        self.request_count = 0

    def match_affiliation(self, affiliation: str) -> dict[str, Any]:
        params = urllib.parse.urlencode({"affiliation": affiliation})
        url = f"https://api.ror.org/v2/organizations?{params}"
        headers = {"Accept": "application/json", "User-Agent": "VeriGraph/0.1.0"}
        if self.request_count:
            self.sleep(self.delay_seconds)
        self.request_count += 1
        payload = self.transport(url, headers)
        items = payload.get("items")
        if not isinstance(items, list):
            raise RORError("ROR affiliation response did not contain items")
        candidates = []
        for item in items:
            organization = item.get("organization", {})
            candidates.append(
                {
                    "ror_id": organization.get("id"),
                    "score": item.get("score"),
                    "chosen": bool(item.get("chosen")),
                    "matching_type": item.get("matching_type"),
                    "substring": item.get("substring"),
                }
            )
        return {"affiliation": affiliation, "candidates": candidates}
