"""OpenRouter model gateway with fallback, usage capture and guardrails."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from verigraph.guardrails import guard_case, guard_proposal

DEFAULT_MODELS = [
    "openai/gpt-4o-mini",
    "google/gemini-2.0-flash-001",
    "meta-llama/llama-3.3-70b-instruct",
]


@dataclass
class GatewayResult:
    proposal: dict[str, Any]
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0
    attempts: int = 1


class OpenRouterGateway:
    """Cost-efficient primary model with OpenRouter model fallbacks.

    The API key is read only from OPENROUTER_API_KEY at runtime. It is never
    written to project files, logs, reports or benchmark outputs.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        models: list[str] | None = None,
        transport: Callable[[dict[str, Any], str], dict[str, Any]] | None = None,
        max_attempts: int = 3,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY", "")
        self.models = models or DEFAULT_MODELS
        self.transport = transport or self._http_transport
        self.max_attempts = max_attempts
        self.last_result: GatewayResult | None = None

    def _http_transport(self, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")
        request = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://rajendra-pd-joshi.github.io/VeriGraph/",
                "X-Title": "VeriGraph",
            },
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)

    def propose(self, case: dict[str, Any]) -> dict[str, Any]:
        safe_case = guard_case(case)
        payload = {
            "models": self.models,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You propose one knowledge-graph repair. Use only supplied evidence. "
                        "Never invent identifiers. Return JSON only with action, route, "
                        "confidence, target_id, target_ids, target_value and rationale. "
                        "Actions: merge, split, replace, reject, no_change. "
                        "Route must be exactly auto or human: auto only when evidence is "
                        "unambiguous, otherwise human. Action meanings: merge = duplicate "
                        "object should merge into canonical target_id; split = merged "
                        "assertion should split into distinct target_ids; replace = wrong "
                        "object or literal should be replaced by target_id or target_value; "
                        "reject = assertion is unsupported and should be removed; "
                        "no_change = assertion is already correct. Copy identifiers and "
                        "values exactly from the supplied evidence or work context."
                    ),
                },
                {"role": "user", "content": json.dumps(safe_case, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 500,
            "provider": {"sort": "price"},
        }
        last_error: Exception | None = None
        total_usage: dict[str, Any] = {}
        started = time.monotonic()
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self.transport(payload, self.api_key)
                for key, value in (response.get("usage") or {}).items():
                    if isinstance(value, (int, float)):
                        total_usage[key] = total_usage.get(key, 0) + value
                content = response["choices"][0]["message"]["content"]
                raw = json.loads(content)
                proposal = guard_proposal(raw, case)
                self.last_result = GatewayResult(
                    proposal=proposal,
                    model=response.get("model", self.models[0]),
                    usage=total_usage,
                    latency_ms=int((time.monotonic() - started) * 1000),
                    attempts=attempt,
                )
                return proposal
            except (KeyError, IndexError, TypeError, ValueError, urllib.error.URLError) as exc:
                last_error = exc
                if attempt < self.max_attempts:
                    payload = {
                        **payload,
                        "messages": payload["messages"] + [{
                            "role": "user",
                            "content": (
                                "Your previous proposal failed validation "
                                f"({type(exc).__name__}: {exc}). Return corrected JSON only, "
                                "using exactly one allowed action and route auto or human, "
                                "with identifiers copied exactly from supplied evidence."
                            ),
                        }],
                    }
                    time.sleep(min(2**attempt, 8))
        raise RuntimeError(f"OpenRouter gateway failed after {self.max_attempts} attempts") from last_error
