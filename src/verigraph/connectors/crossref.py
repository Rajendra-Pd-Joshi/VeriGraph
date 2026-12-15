"""Crossref batch DOI connector."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

Transport = Callable[[str, dict[str, str]], dict[str, Any]]


class CrossrefError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def normalize_doi(value: str) -> str:
    doi = value.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi.lower()


def urllib_transport(url: str, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise CrossrefError(
            f"Crossref returned HTTP {exc.code}: {detail}", status=exc.code
        ) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CrossrefError(f"Crossref request failed: {exc}") from exc


class CrossrefClient:
    """Fetch DOI metadata in batches of at most 50.

    Public-pool filter/query requests are limited to one per second with
    concurrency one, so the default delay is just over one second. A mailto
    supplied through the environment enables the polite pool; it is never
    written to manifests.
    """

    def __init__(
        self,
        config: dict[str, Any],
        *,
        mailto: str | None = None,
        transport: Transport = urllib_transport,
        delay_seconds: float = 1.05,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.mailto = mailto
        self.transport = transport
        self.delay_seconds = delay_seconds
        self.sleep = sleep
        self.request_count = 0

    def fetch_batch(self, dois: list[str]) -> list[dict[str, Any]]:
        if not dois or len(dois) > 50:
            raise ValueError("Crossref batch must contain 1-50 DOIs")
        normalized = [normalize_doi(doi) for doi in dois]
        params: dict[str, str] = {
            "filter": ",".join(f"doi:{doi}" for doi in normalized),
            "rows": str(len(normalized)),
            "select": ",".join(self.config["crossref"]["select"]),
        }
        if self.mailto:
            params["mailto"] = self.mailto
        url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
        headers = {
            "Accept": "application/json",
            "User-Agent": "VeriGraph/0.1.0",
        }
        if self.request_count:
            self.sleep(self.delay_seconds)
        self.request_count += 1
        payload = self.transport(url, headers)
        items = payload.get("message", {}).get("items")
        if not isinstance(items, list):
            raise CrossrefError("Crossref response did not contain message.items")
        for item in items:
            item.pop("abstract", None)
        return items

    def fetch_dois(
        self, dois: list[str], *, batch_size: int = 50
    ) -> tuple[list[dict[str, Any]], list[str]]:
        if not 1 <= batch_size <= 50:
            raise ValueError("batch_size must be between 1 and 50")
        records: list[dict[str, Any]] = []
        found: set[str] = set()
        for start in range(0, len(dois), batch_size):
            batch = dois[start : start + batch_size]
            items = self.fetch_batch(batch)
            records.extend(items)
            found.update(normalize_doi(str(item.get("DOI", ""))) for item in items)
        missing = [doi for doi in dois if normalize_doi(doi) not in found]
        return records, missing
