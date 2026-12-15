"""OpenAlex works connector.

The API key is read from ``OPENALEX_API_KEY`` by the CLI and sent only in the
Authorization header. It is never written to snapshot manifests.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Transport = Callable[[str, dict[str, str]], dict[str, Any]]


class OpenAlexError(RuntimeError):
    """Raised when OpenAlex cannot return a usable page."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class OpenAlexPage:
    results: list[dict[str, Any]]
    next_cursor: str | None
    count: int | None


def build_filter(config: dict[str, Any]) -> str:
    years = config["publication_years"]
    types = "|".join(config["work_types"])
    return (
        f"publication_year:{years['from']}-{years['to']},"
        f"type:{types},language:{config['language']},is_retracted:false"
    )


def build_params(
    config: dict[str, Any], *, search: str, cursor: str, per_page: int = 100
) -> dict[str, str]:
    if not 1 <= per_page <= 100:
        raise ValueError("per_page must be between 1 and 100")
    return {
        "search": search,
        "filter": build_filter(config),
        "select": ",".join(config["openalex"]["select"]),
        "per_page": str(per_page),
        "cursor": cursor,
    }


def urllib_transport(url: str, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise OpenAlexError(
            f"OpenAlex returned HTTP {exc.code}: {detail}", status=exc.code
        ) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise OpenAlexError(f"OpenAlex request failed: {exc}") from exc


class OpenAlexClient:
    def __init__(
        self,
        config: dict[str, Any],
        *,
        api_key: str | None = None,
        transport: Transport = urllib_transport,
    ) -> None:
        self.config = config
        self.api_key = api_key
        self.transport = transport
        self.request_count = 0

    def fetch_page(
        self, *, search: str, cursor: str, per_page: int = 100
    ) -> OpenAlexPage:
        params = build_params(
            self.config, search=search, cursor=cursor, per_page=per_page
        )
        endpoint = self.config["openalex"]["endpoint"]
        url = f"{endpoint}?{urllib.parse.urlencode(params)}"
        headers = {
            "Accept": "application/json",
            "User-Agent": "VeriGraph/0.1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        self.request_count += 1
        payload = self.transport(url, headers)
        results = payload.get("results")
        meta = payload.get("meta", {})
        if not isinstance(results, list) or not isinstance(meta, dict):
            raise OpenAlexError("OpenAlex response did not contain results/meta")
        return OpenAlexPage(
            results=results,
            next_cursor=meta.get("next_cursor"),
            count=meta.get("count"),
        )

    def fetch_candidates(
        self, *, search: str, candidate_cap: int
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch up to candidate_cap records using cursor pagination."""
        records: list[dict[str, Any]] = []
        cursor = "*"
        pages = 0
        while len(records) < candidate_cap:
            per_page = min(100, candidate_cap - len(records))
            page = self.fetch_page(search=search, cursor=cursor, per_page=per_page)
            pages += 1
            records.extend(page.results)
            if not page.results or not page.next_cursor:
                break
            cursor = page.next_cursor
        return records[:candidate_cap], pages
