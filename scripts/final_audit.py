#!/usr/bin/env python3
"""Generate/check VeriGraph's final evidence audit and completion status."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def build_audit() -> dict:
    claims = _load("reports/claim_ledger.json")["claims"]
    deployment = _load("reports/deployment_parity_results.json")
    triage = _load("reports/reliability_triage_results.json")
    adjudication = _load("reports/adjudication_status.json")
    return {
        "audit": "verigraph-final-evidence-audit",
        "version": "0.1.0",
        "verdict": "complete except named external gates",
        "claim_status_counts": dict(sorted(Counter(c["status"] for c in claims).items())),
        "claims": [
            {"claim_id": c["claim_id"], "status": c["status"], "value": c["value"],
             "evidence": c["evidence"], "limitation": c["limitation"]}
            for c in claims
        ],
        "acceptance_criteria": [
            {"criterion": "Fresh checkout reproduces benchmark build from manifests",
             "status": "partial",
             "evidence": "Manifests, scripts, hashes and recorded reports are in Git; raw snapshots are excluded and source APIs can change. No fresh-clone source rebuild is claimed."},
            {"criterion": "Every active assertion has provenance",
             "status": "verified-for-graph-v0",
             "evidence": "Graph v0 profile records 146,232/146,232 assertions with source and activity provenance; later graph preserves assertion lineage."},
            {"criterion": "Every accepted repair has evidence, validation and decision history",
             "status": "implemented-not-live-adjudicated",
             "evidence": "Repair workflow records evidence/validation/routing; no natural-conflict repairs have been human-accepted yet."},
            {"criterion": "Ambiguous repairs cannot bypass human review",
             "status": "verified-in-synthetic-workflow",
             "evidence": "LangGraph interrupt/resume and reliability abstention route ambiguous/misleading cases; combined corruption is fully routed."},
            {"criterion": "Baselines and ablations share an evaluation harness",
             "status": "partial",
             "evidence": "Rule, hybrid, ML, ablation, stress and reliability methods share recorded harnesses; live LLM-only baseline is recorded on the synthetic test split."},
            {"criterion": "Headline metrics include version, split, method and uncertainty/status",
             "status": "verified",
             "evidence": "Claim ledger and technical report attach evidence, status and limitation to every headline claim."},
            {"criterion": "Public deployment works without private credentials for read-only exploration",
             "status": "partial",
             "evidence": "Static GitHub Pages demo is public and Steps 6.30-6.33 are pushed; refreshed-demo verification and live Docker/PostgreSQL API remain gated."},
            {"criterion": "README explains problem, architecture, data, method, results, limitations and contribution",
             "status": "verified",
             "evidence": "README plus technical report, related work, reproducibility and completion-status documents."},
            {"criterion": "No CV/motivation metric without a recorded run",
             "status": "verified-by-ledger-rule",
             "evidence": "Safe wording below quotes only ledger claims with status/limitation."},
        ],
        "external_gates": [
            {"gate": "GitHub Actions CI", "status": "externally-gated",
             "next_action": "Workflow added manually at commit 8e73641; verify the first Actions run result before claiming CI green."},
            {"gate": "GitHub Pages refresh", "status": "externally-gated",
             "next_action": "Independently verify the refreshed 9-panel demo and headline stats on GitHub Pages."},
            {"gate": "Natural-conflict adjudication", "status": "partially-adjudicated",
             "next_action": f"Continue adjudication batches and add a second adjudicator for kappa; currently {adjudication['final_labelled']}/390 labelled ({adjudication['labelled_fraction']:.1%}), AI-assisted batches."},
            {"gate": "Entity merge review", "status": "review-gated",
             "next_action": "Review 1,403 merge proposals and 19 contested identities before applying any merge."},
            {"gate": "Live Docker/PostgreSQL/pgvector", "status": deployment["live_postgres"]["status"],
             "next_action": "Run Compose, migration --apply, embedding population and /similar on a Docker/PostgreSQL host."},
        ],
        "llm_spend_usd": 0.06641025,
        "safe_wording": [
            "Built VeriGraph, a provenance-aware scholarly knowledge-graph repair prototype integrating OpenAlex, Crossref, ROR and Wikidata into 96,696 entities and 161,595 assertions.",
            "Implemented assertion-level provenance, deterministic constraints, LangGraph human interrupt/resume, reliability/corroboration-aware abstention, RDF/SHACL export and a 9-panel evidence dashboard.",
            "On a 600-case controlled-corruption benchmark, hybrid repair reached 100% exact repair with 33.3% human routing (synthetic ceiling, not real-world accuracy); reliability-aware abstention recovered misleading-evidence exact repair from 7.8% to 66.7% with full human routing in synthetic stress tests.",
            "Published a 390-case natural-conflict benchmark for adjudication (124/390 labelled in AI-assisted batches) and silver-labelled lexical candidate retrieval (Recall@5 94.4%, MRR 0.908 on natural variants).",
        ],
        "unsafe_wording": [
            "100% accurate knowledge-graph repair / production-ready autonomous repair.",
            "State-of-the-art, first, or novel truth-discovery/entity-resolution method.",
            "Hallucination reduced in live models, or cost/latency optimised beyond the recorded run.",
            "Natural-conflict accuracy, adjudicated quality, or applied entity merges.",
            "Pretrained semantic embeddings or full-graph retrieval recall.",
            "Live Docker/PostgreSQL deployment or GitHub CI verified.",
        ],
    }


def render_completion(audit: dict) -> str:
    criteria = "\n".join(
        f"- **{c['status']}** — {c['criterion']}. {c['evidence']}"
        for c in audit["acceptance_criteria"]
    )
    gates = "\n".join(
        f"- **{g['gate']}** ({g['status']}): {g['next_action']}"
        for g in audit["external_gates"]
    )
    safe = "\n".join(f"- {item}" for item in audit["safe_wording"])
    unsafe = "\n".join(f"- {item}" for item in audit["unsafe_wording"])
    counts = ", ".join(f"{k} {v}" for k, v in audit["claim_status_counts"].items())
    return f"""# VeriGraph completion status (Step 6.33)

## Blunt verdict

**Complete except named external gates.** The local system, benchmarks,
dashboard, technical report, claim ledger, related-work positioning and
reproducibility package are built and verified. VeriGraph is **not**
fully complete under every Step 5 acceptance criterion until the gates
below close. Do not round this up to live, adjudicated, or real-world
validated.

Claim ledger status counts: {counts}. LLM spend: USD {audit['llm_spend_usd']}.

## Done and verified locally

- Four-source scholarly graph with assertion provenance and contested
  values preserved rather than overwritten.
- Constraint engine, controlled-corruption benchmark, rule/hybrid/ML
  baselines, ablations and stress scenarios.
- Real LangGraph repair workflow with checkpointing and human
  interrupt/resume.
- Reliability/corroboration-aware abstention and natural-conflict triage.
- RDF/SHACL export, downstream QA behaviour evaluation, entity-resolution
  audit, lexical-hash candidate retrieval.
- SQLite/PostgreSQL API backend parity code, embedding population code,
  9-panel evidence dashboard, technical report and claim ledger.

## Synthetic / silver / unlabelled / mock-tested

- Hybrid 100% is a controlled-corruption synthetic ceiling.
- Reliability recovery is a synthetic stress result with hand-set policy.
- Lexical retrieval labels are silver labels; encoder is not pretrained.
- Natural conflicts are 124/390 labelled (AI-assisted batches); triage is not accuracy.
- PostgreSQL parity is fake-connection/dry-run tested, not live-verified.
- Downstream provenance-aware perfection is by construction.

## Step 5 acceptance criteria

{criteria}

## External gates / not done

{gates}

## Safe CV / motivation wording

{safe}

## Unsafe wording — do not use

{unsafe}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    audit = build_audit()
    audit_text = json.dumps(audit, indent=2, sort_keys=True) + "\n"
    completion_text = render_completion(audit)
    outputs = {
        ROOT / "reports" / "final_evidence_audit.json": audit_text,
        ROOT / "docs" / "COMPLETION_STATUS.md": completion_text,
    }
    if args.check:
        stale = [str(p.relative_to(ROOT)) for p, text in outputs.items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("stale final audit outputs:", ", ".join(stale))
            return 1
        print("final evidence audit and completion status match recorded evidence")
        return 0
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8")
        print(path.relative_to(ROOT), hashlib.sha256(text.encode()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
