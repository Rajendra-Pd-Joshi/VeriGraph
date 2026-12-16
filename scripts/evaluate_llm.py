#!/usr/bin/env python3
"""Run the OpenRouter LLM-only baseline. Requires OPENROUTER_API_KEY."""

import argparse
import json
from pathlib import Path

from verigraph.llm_evaluation import evaluate_llm


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="data/benchmark/cases.jsonl")
    parser.add_argument("--output", default="reports/llm_evaluation_results.json")
    parser.add_argument("--split", default="test")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    print(
        json.dumps(
            evaluate_llm(
                Path(args.cases), Path(args.output), split=args.split, limit=args.limit
            ),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
