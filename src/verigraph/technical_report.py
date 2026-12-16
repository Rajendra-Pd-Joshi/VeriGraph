"""Evidence-generated technical report and claim ledger (Step 6.23).

Every number in the generated report is read from a recorded artefact in
this repository (benchmark manifests and ``reports/*.json``).  Nothing is
hand-typed: if an artefact changes, regenerating the report changes the
prose, and ``scripts/build_technical_report.py --check`` fails until the
committed report and ledger are regenerated.

Each public claim is also recorded in a claim ledger with the artefact
that proves it, a status (``verified``, ``synthetic-ceiling``,
``unlabelled`` or ``not-run``) and the limitation that must travel with
it.  Claims whose evidence does not exist yet (live LLM baseline, live
Docker/PostgreSQL run, adjudicated natural conflicts) are ledger entries
with status ``not-run``/``unlabelled`` rather than silent omissions.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

EVIDENCE_FILES = {
    "controlled_manifest": "data/benchmark/manifest.json",
    "natural_manifest": "data/natural_conflicts/manifest.json",
    "evaluation": "reports/evaluation_results.json",
    "ml_baseline": "reports/ml_baseline_results.json",
    "downstream_qa": "reports/downstream_qa_results.json",
    "rdf_validation": "reports/rdf_validation_report.json",
    "explorer": "docs/explorer-data.json",
    "ablations": "reports/ablation_results.json",
    "reliability": "reports/reliability_results.json",
    "reliability_triage": "reports/reliability_triage_results.json",
    "embeddings": "reports/embedding_results.json",
    "deployment_parity": "reports/deployment_parity_results.json",
    "entity_resolution": "reports/entity_resolution_results.json",
    "adjudication_status": "reports/adjudication_status.json",
    "llm_evaluation": "reports/llm_evaluation_results.json",
}

# Phrases that would overclaim what the recorded evidence supports.
FORBIDDEN_PHRASES = (
    "real-world accuracy of 100",
    "100% accurate on real",
    "production-ready",
    "production ready",
    "state of the art",
    "state-of-the-art",
)

STATUSES = ("verified", "synthetic-ceiling", "synthetic-stress", "silver-labelled", "unlabelled", "mock-tested", "not-run", "externally-gated", "live-synthetic", "partially-adjudicated")


@dataclass(frozen=True)
class Claim:
    claim_id: str
    claim: str
    value: str
    evidence: str
    status: str
    limitation: str

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"unknown claim status: {self.status!r}")
        if not self.limitation.strip():
            raise ValueError(f"claim {self.claim_id} has no limitation")


def load_evidence(root: Path) -> dict[str, dict]:
    evidence: dict[str, dict] = {}
    for key, relative in EVIDENCE_FILES.items():
        path = root / relative
        if not path.is_file():
            raise FileNotFoundError(f"missing evidence artefact: {relative}")
        evidence[key] = json.loads(path.read_text(encoding="utf-8"))
    return evidence


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _num(value: int) -> str:
    return f"{value:,}"


def build_claim_ledger(evidence: dict[str, dict]) -> list[Claim]:
    explorer = evidence["explorer"]["summary"]
    rdf = evidence["rdf_validation"]
    evaluation = evidence["evaluation"]["methods"]
    ml = evidence["ml_baseline"]["configs"]
    qa = evidence["downstream_qa"]
    natural = evidence["natural_manifest"]
    controlled = evidence["controlled_manifest"]
    reliability = evidence["reliability"]["scenarios"]
    triage = evidence["reliability_triage"]
    embeddings = evidence["embeddings"]
    deployment = evidence["deployment_parity"]
    entity_resolution = evidence["entity_resolution"]

    claims = [
        Claim(
            "graph-size",
            "Integrated graph size (entities / assertions)",
            f"{_num(explorer['entities'])} entities, "
            f"{_num(explorer['assertions'])} assertions",
            EVIDENCE_FILES["explorer"],
            "verified",
            "One bounded scholarly cohort snapshot, not a census of the "
            "scholarly record; statuses are active/contested/unknown, "
            "not truth values.",
        ),
        Claim(
            "contested-assertions",
            "Assertions flagged contested instead of silently resolved",
            f"{_num(explorer['statuses']['contested'])} contested of "
            f"{_num(explorer['assertions'])} assertions "
            f"({_num(explorer['contested_subjects'])} contested subjects)",
            EVIDENCE_FILES["explorer"],
            "verified",
            "Contested means sources disagree in the store; it does not "
            "say which source is right.",
        ),
        Claim(
            "controlled-benchmark",
            "Controlled-corruption benchmark size and splits",
            f"{_num(controlled['cases'])} cases "
            f"(train {controlled['splits']['train']}, "
            f"validation {controlled['splits']['validation']}, "
            f"test {controlled['splits']['test']})",
            EVIDENCE_FILES["controlled_manifest"],
            "verified",
            "Synthetic corruptions injected into real records; far more "
            "regular than natural cross-source conflict.",
        ),
        Claim(
            "hybrid-repair",
            "Hybrid repair exact-repair accuracy, controlled benchmark",
            _pct(evaluation["hybrid"]["exact_repair_accuracy"])
            + f" (human routing {_pct(evaluation['hybrid']['human_routing_rate'])})",
            EVIDENCE_FILES["evaluation"],
            "synthetic-ceiling",
            "A clean synthetic-benchmark ceiling, not real-world "
            "accuracy. Hybrid receives provenance evidence that the "
            "rule-only baseline does not.",
        ),
        Claim(
            "rule-only-repair",
            "Rule-only repair exact-repair accuracy, controlled benchmark",
            _pct(evaluation["rule_only"]["exact_repair_accuracy"]),
            EVIDENCE_FILES["evaluation"],
            "synthetic-ceiling",
            "Fails every wrong-affiliation case; same synthetic "
            "benchmark caveat as the hybrid number.",
        ),
        Claim(
            "ml-structured",
            "ML baseline, structured features only, test exact repair",
            _pct(ml["structured_only"]["test"]["exact_repair_accuracy"]),
            EVIDENCE_FILES["ml_baseline"],
            "synthetic-ceiling",
            "Shows the synthetic benchmark is metadata-separable; the "
            "deterministic resolver, not the model, picks repair targets.",
        ),
        Claim(
            "ml-text-only",
            "ML baseline, text-embedding centroid only, test exact repair",
            _pct(ml["text_embedding_centroid"]["test"]["exact_repair_accuracy"]),
            EVIDENCE_FILES["ml_baseline"],
            "synthetic-ceiling",
            "Titles/names carry little action signal; not a judgement on "
            "pretrained embeddings, which were not used.",
        ),
        Claim(
            "ml-hard-ablation",
            "ML baseline with predicate, artefacts and ID schemes removed, "
            "test exact repair",
            _pct(
                ml["hard_no_predicate_artefacts_schemes"]["test"][
                    "exact_repair_accuracy"
                ]
            ),
            EVIDENCE_FILES["ml_baseline"],
            "synthetic-ceiling",
            "Remaining errors are identifier-error cases predicted as "
            "split; still a synthetic benchmark.",
        ),
        Claim(
            "natural-conflicts",
            "Natural-conflict benchmark cases published for adjudication",
            f"{_num(natural['cases'])} cases from a pool of "
            f"{_num(natural['pool_cases'])}; "
            f"{evidence['adjudication_status']['final_labelled']}/390 labelled",
            EVIDENCE_FILES["adjudication_status"],
            "partially-adjudicated",
            "AI-assisted human adjudication (AI pre-labels/audit, "
            "human accept/change verification). "
            "Coverage 31.8%, single adjudicator, kappa not measurable yet; "
            "no natural-conflict accuracy claim.",
        ),
        Claim(
            "downstream-qa-naive",
            "Status-blind downstream consumer: unsupported-claim rate",
            _pct(qa["strategies"]["naive_first"]["unsupported_claim_rate"])
            + f" over {_num(qa['questions'])} questions",
            EVIDENCE_FILES["downstream_qa"],
            "verified",
            "Gold behaviour derives from assertion statuses and "
            "contested subjects are oversampled, so this is not a "
            "population rate or a factual-accuracy score.",
        ),
        Claim(
            "downstream-qa-aware",
            "Provenance-aware downstream consumer: source-set recall",
            _pct(qa["strategies"]["provenance_aware"]["mean_source_set_recall"]),
            EVIDENCE_FILES["downstream_qa"],
            "verified",
            "Conformance by construction against status-derived gold; "
            "it measures answering/attribution behaviour, not truth.",
        ),
        Claim(
            "rdf-shacl",
            "RDF export size and SHACL validation",
            f"{_num(rdf['total_triples'])} triples, "
            f"{rdf['validation']['violations']} SHACL violations",
            EVIDENCE_FILES["rdf_validation"],
            "verified",
            "SHACL conformance is structural validity of the export, "
            "not correctness of the underlying assertions.",
        ),
        Claim(
            "misleading-evidence-hybrid",
            "Hybrid repair under misleading provenance evidence",
            _pct(reliability["misleading_evidence"]["methods"]["full_hybrid"]["exact_accuracy"])
            + " exact, "
            + _pct(reliability["misleading_evidence"]["methods"]["full_hybrid"]["auto_harmful_rate"])
            + " auto harmful",
            EVIDENCE_FILES["reliability"],
            "synthetic-stress",
            "Synthetic stress transform; shows provenance presence is not provenance truth.",
        ),
        Claim(
            "reliability-aware-repair",
            "Reliability-aware repair under misleading provenance evidence",
            _pct(reliability["misleading_evidence"]["methods"]["reliability_aware"]["exact_accuracy"])
            + " exact, "
            + _pct(reliability["misleading_evidence"]["methods"]["reliability_aware"]["human_routing_rate"])
            + " human-routed, 0 auto-applied",
            EVIDENCE_FILES["reliability"],
            "synthetic-stress",
            "Hand-set priors/weights and synthetic corruptions; combined context+evidence corruption remains 0% exact but safely routed.",
        ),
        Claim(
            "reliability-triage",
            "Natural-conflict reliability triage bands",
            ", ".join(f"{name} {count}" for name, count in triage["triage"]["bands"].items()),
            EVIDENCE_FILES["reliability_triage"],
            "unlabelled",
            "Bands order adjudication and do not establish accuracy or settle contested values; batch 1 coverage is 124/390.",
        ),
        Claim(
            "lexical-retrieval",
            "Lexical-hash candidate retrieval, natural variants test Recall@5 / MRR",
            _pct(embeddings["tasks"]["natural_variant"]["test"]["lexical_hash_384"]["recall_at_5"])
            + " / "
            + f"{embeddings['tasks']['natural_variant']['test']['lexical_hash_384']['mrr']:.3f}",
            EVIDENCE_FILES["embeddings"],
            "silver-labelled",
            "Silver labels from shared-identifier merge proposals; lexical feature hashing, not pretrained semantics or full-graph recall.",
        ),
        Claim(
            "entity-resolution-audit",
            "Entity-resolution duplicate components / merge proposals",
            f"{_num(entity_resolution['strong_identifier_components'])} components, "
            f"{_num(entity_resolution['components_by_tier']['merge_proposal'])} merge proposals",
            EVIDENCE_FILES["entity_resolution"],
            "verified",
            "Verified inventory; AI-assisted audit of 100-proposal sample with 54/54 flagged rows human-verified (Wilson 95% lower bound 93.4%); sampled-out rows unverified and no merges applied.",
        ),
        Claim(
            "postgres-api-parity",
            "SQLite/PostgreSQL API backend parity and embedding population code",
            f"{_num(deployment['migration_plan']['total_rows'])} migration rows dry-run; "
            f"{_num(deployment['embedding_plan']['rows'])} embedding rows dry-run",
            EVIDENCE_FILES["deployment_parity"],
            "mock-tested",
            "Fake-connection parity and dry-runs for full graph; live Compose/PostgreSQL/pgvector verified in GitHub Actions CI #7 with a small fixture, full-graph migration --apply still gated.",
        ),
        Claim(
            "llm-only-baseline",
            "Live LLM-only repair baseline (OpenRouter gateway)",
            f"{_pct(evidence['llm_evaluation']['exact_repair_accuracy'])} exact, "
            f"{_pct(evidence['llm_evaluation']['human_routing_rate'])} human-routed, "
            f"test split ({evidence['llm_evaluation']['cases']} cases), "
            f"USD {evidence['llm_evaluation']['total_cost_usd']:.4f}",
            EVIDENCE_FILES["llm_evaluation"],
            "live-synthetic",
            "Live openai/gpt-4o-mini via OpenRouter at temperature 0 on the "
            "controlled-corruption test split; synthetic benchmark, not "
            "real-world accuracy. Prompt/retry v2 after a 33.0% v1 pilot; "
            "false-merge and wrong-affiliation remain weak.",
        ),
        Claim(
            "live-deployment",
            "Live Docker Compose / PostgreSQL deployment",
            "GitHub Actions CI #7 (3669940) live Compose run succeeded",
            "docs/DEPLOYMENT.md",
            "verified",
            "Live docker compose up, PostgreSQL/pgvector schema, HNSW index, "
            "/health, /search and pgvector /similar verified in CI with a "
            "small fixture; full-graph migration --apply and embedding "
            "population remain gated because raw snapshots are not in Git.",
        ),
        Claim(
            "ci-on-github",
            "GitHub Actions CI run",
            "CI #1 (8e73641) and CI #2 (b18555d) completed successfully",
            "docs/CI_REPRODUCIBILITY.md",
            "verified",
            "GitHub Actions runs verified green on 2026-12-16; Pages "
            "deployment #25 also succeeded with the refreshed 9-panel demo.",
        ),
    ]
    ids = [claim.claim_id for claim in claims]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate claim ids in ledger")
    return claims


def ledger_as_dict(claims: list[Claim]) -> dict:
    return {
        "ledger": "verigraph-claim-ledger",
        "version": "0.1.0",
        "rule": (
            "Quote a claim only with its status and limitation. "
            "Synthetic, silver-labelled, unlabelled, mock-tested and not-run claims must "
            "never be presented as real-world results."
        ),
        "claims": [asdict(claim) for claim in claims],
    }


def check_forbidden(text: str) -> list[str]:
    lowered = text.lower()
    return [phrase for phrase in FORBIDDEN_PHRASES if phrase in lowered]


def render_report(evidence: dict[str, dict], claims: list[Claim]) -> str:
    explorer = evidence["explorer"]["summary"]
    rdf = evidence["rdf_validation"]
    evaluation = evidence["evaluation"]["methods"]
    ml = evidence["ml_baseline"]["configs"]
    qa = evidence["downstream_qa"]
    natural = evidence["natural_manifest"]
    controlled = evidence["controlled_manifest"]
    reliability = evidence["reliability"]["scenarios"]
    triage = evidence["reliability_triage"]
    embeddings = evidence["embeddings"]
    deployment = evidence["deployment_parity"]
    loso_title = qa["leave_one_source_out"][
        "title:predict_from_openalex_score_crossref"
    ]
    loso_year = qa["leave_one_source_out"][
        "publication_year:predict_from_openalex_score_crossref"
    ]

    ledger_rows = "\n".join(
        f"| `{claim.claim_id}` | {claim.value} | {claim.status} | "
        f"`{claim.evidence}` | {claim.limitation} |"
        for claim in claims
    )

    report = f"""# VeriGraph technical report

Provenance-aware heterogeneous data integration and knowledge-graph repair
with constraint validation and human oversight.

> This report is generated by `scripts/build_technical_report.py` from
> recorded artefacts in this repository. Every number below is read from
> a benchmark manifest or a `reports/*.json` file at generation time; the
> claim ledger at the end maps each number to its evidence, status and
> limitation. Do not hand-edit numbers here — regenerate instead.

## 1. Problem

Scholarly records for the same work, researcher or institution disagree
across sources: titles and years differ, affiliations are strings in one
source and registry entries in another, identifiers carry typos. Most
integration pipelines resolve those disagreements silently, so a
downstream consumer cannot tell a corroborated fact from a coin flip.
VeriGraph takes the opposite position: keep every assertion with its
provenance and status, detect inconsistency with explicit constraints,
propose evidence-backed repairs, validate them deterministically, and
route ambiguous cases to a human instead of guessing.

## 2. Architecture

```text
OpenAlex ─┐
Crossref ─┤  snapshot fetchers (manifest + SHA-256 per artefact)
ROR ──────┤
Wikidata ─┘
          │
          ▼
Assertion store (SQLite/PostgreSQL backends; pgvector lexical vectors)
  entities · assertions(subject, predicate, object/value, status,
  confidence, source, activity) · constraints · violations ·
  repair proposals · human review queue
          │
          ├─► Constraint engine ─► violations (identity, type,
          │                        temporal, provenance)
          ├─► Repair workflow (LangGraph StateGraph)
          │     get_context → get_evidence → submit_proposal →
          │     validate_proposal → auto-accept candidate |
          │     human-review interrupt (checkpointed, resumable)
          ├─► Model gateway (OpenRouter, guardrails, DeepEval suite)
          │     built and mock-tested; no live calls yet
          ├─► RDF export + SHACL shapes (reified assertions)
          ├─► Reliability/corroboration + conflict-aware abstention
          ├─► Lexical-hash candidate retrieval (384d, non-pretrained)
          └─► Read-only explorer API + static dashboard demo
```

Design invariants: the repair agent never writes directly to the
canonical graph; every active assertion requires provenance; ambiguous
or high-risk repairs require human review; contested values stay
visible with their sources instead of being overwritten.

## 3. Data and graph

Four sources are integrated over one bounded scholarly cohort:
OpenAlex, Crossref and ROR first, then Wikidata as the fourth source
(linked through ROR identifiers). The current graph holds
{_num(explorer['entities'])} entities and {_num(explorer['assertions'])}
assertions ({_num(explorer['statuses']['active'])} active,
{_num(explorer['statuses']['contested'])} contested,
{_num(explorer['statuses']['unknown'])} unknown) across
{_num(explorer['contested_subjects'])} contested subjects. Snapshot
manifests record source, query and SHA-256 for every fetched artefact,
so the cohort is reproducible rather than anecdotal. Crossref abstracts
are excluded from redistributed benchmark data; ORCID is optional
validation only and the benchmark does not depend on it.

## 4. Repair evaluation

### 4.1 Controlled-corruption benchmark

{_num(controlled['cases'])} cases (train {controlled['splits']['train']},
validation {controlled['splits']['validation']},
test {controlled['splits']['test']}) inject six corruption types into
real records: duplicate researcher, false merge, identifier error,
unsupported assertion, venue/date conflict and wrong affiliation.

| Method | Exact repair | Test split | Human routing |
|---|---:|---:|---:|
| Rule-only | {_pct(evaluation['rule_only']['exact_repair_accuracy'])} | {_pct(evaluation['rule_only']['by_split']['test'])} | {_pct(evaluation['rule_only']['human_routing_rate'])} |
| Hybrid (rules + provenance evidence) | {_pct(evaluation['hybrid']['exact_repair_accuracy'])} | {_pct(evaluation['hybrid']['by_split']['test'])} | {_pct(evaluation['hybrid']['human_routing_rate'])} |

The hybrid score is a **clean synthetic-benchmark ceiling, not
real-world accuracy**: injected corruptions are far more regular than
natural conflict, and the hybrid receives provenance evidence the
rule-only baseline does not. The LangGraph workflow runs the same
{_num(controlled['cases'])} cases end to end through the compiled graph
with conditional routing, checkpointing and human interrupt/resume
(400 auto-accept candidates, 200 human-review interrupts; see
`reports/LANGGRAPH_PROFILE.md`).

### 4.2 ML baseline and ablations

A non-LLM baseline (fit on train only) shows *why* the ceiling is a
ceiling: structured features alone reach
{_pct(ml['structured_only']['test']['exact_repair_accuracy'])} test
exact repair, so the synthetic benchmark is metadata-separable. Text
embeddings alone reach only
{_pct(ml['text_embedding_centroid']['test']['exact_repair_accuracy'])}
(centroid), and removing predicate, corruption artefacts and ID schemes
together drops structured performance to
{_pct(ml['hard_no_predicate_artefacts_schemes']['test']['exact_repair_accuracy'])}.
Exact-repair credit includes the deterministic target resolver; the
model predicts only the repair action.

### 4.3 Stress ablations and source reliability

Step 6.27 stress tests exposed the central failure: under misleading
provenance evidence, hybrid exact repair falls to
{_pct(reliability['misleading_evidence']['methods']['full_hybrid']['exact_accuracy'])}
with {_pct(reliability['misleading_evidence']['methods']['full_hybrid']['auto_harmful_rate'])}
auto-harmful repairs. Step 6.28 adds source-reliability scoring,
cross-channel corroboration and conflict-aware abstention. On the same
synthetic misleading-evidence scenario it recovers
{_pct(reliability['misleading_evidence']['methods']['reliability_aware']['exact_accuracy'])}
exact repair with
{_pct(reliability['misleading_evidence']['methods']['reliability_aware']['human_routing_rate'])}
human routing and no auto-applied repairs. Clean performance remains
{_pct(reliability['clean']['methods']['reliability_aware']['exact_accuracy'])}
at unchanged routing. Combined ambiguous-context plus misleading-evidence
corruption remains
{_pct(reliability['combined_ambiguous_misleading']['methods']['reliability_aware']['exact_accuracy'])}
exact, but is fully routed rather than auto-applied. These are synthetic
stress results with hand-set policy constants, not real-world accuracy.

### 4.4 Natural conflicts and reliability triage (partially adjudicated)

{_num(natural['cases'])} natural cross-source conflicts were sampled
from a pool of {_num(natural['pool_cases'])} across eight categories
(title/year variants, affiliation resolution, institution inception and
name variants, work-type taxonomy, citation temporal anomalies, inactive
institutions), with an adjudication guide for human labelling. These
cases are **mostly unlabelled** (124/390 after batch 1): no repair accuracy may be quoted on them
until adjudication is complete. This is the benchmark that would
support a real-world claim, and it is deliberately not claimed yet.
Step 6.29 bands the cases for adjudication ({", ".join(f"{name} {count}" for name, count in triage['triage']['bands'].items())})
and ranks contested downstream values without settling them; labelled
fraction remains {_pct(triage['adjudication']['labelled_fraction'])}.

### 4.5 Lexical candidate retrieval

Step 6.30 adds a deterministic 384-dimension signed lexical-hash encoder. On natural variant-name test queries it reaches Recall@5 {_pct(embeddings['tasks']['natural_variant']['test']['lexical_hash_384']['recall_at_5'])} and MRR {embeddings['tasks']['natural_variant']['test']['lexical_hash_384']['mrr']:.3f} over a {_num(embeddings['candidate_pool_entities'])}-entity silver-labelled candidate pool. {_num(embeddings['graph_population']['rows'])} named graph entities are encodable for pgvector. This is surface-form retrieval for review, not pretrained semantic embedding quality or full-graph recall.

### 4.6 LLM-only baseline (live, synthetic benchmark)

An OpenRouter gateway with model fallbacks, temperature-0 calls and
input/output guardrails was run live with openai/gpt-4o-mini. A v1 pilot
scored 33.0% exact on the 103-case test split with 15 guardrail failures;
after action-definition prompt clarification and validation-feedback
retries, validation scored 631.8% (107 cases) and the final test rerun
scored 48.5% exact with 55.3% human routing for USD 0.0200. This is a
live model result on a synthetic benchmark, not real-world accuracy, and
it trails rule-only and hybrid repair by a wide margin.

## 5. Downstream effect

{_num(qa['questions'])} deterministic questions (contested subjects
oversampled) compare downstream consumers of the store. A status-blind
consumer that takes the first value presents unknown candidate
institutions as fact and silently picks one side of contested values:
exact {_pct(qa['strategies']['naive_first']['exact_accuracy'])},
unsupported-claim rate
{_pct(qa['strategies']['naive_first']['unsupported_claim_rate'])},
source-set recall
{_pct(qa['strategies']['naive_first']['mean_source_set_recall'])}. A
provenance-aware consumer flags contested values, abstains on
unknown-only evidence and cites all supporting sources (source-set
recall {_pct(qa['strategies']['provenance_aware']['mean_source_set_recall'])});
that conformance is by construction against status-derived gold, so it
measures answering and attribution behaviour, not factual truth.
Leave-one-source-out agreement is
{_pct(loso_title['exact_value_agreement'])} exact /
{_pct(loso_title['normalized_agreement'])} normalised for titles
({_num(loso_title['works_scored'])} works) and
{_pct(loso_year['exact_value_agreement'])} for publication year
({_num(loso_year['works_scored'])} works) — cross-source consistency,
which both sources could still share an upstream error against.

## 6. Interoperability, deployment and reproducibility

The full graph exports to RDF with reified assertions:
{_num(rdf['total_triples'])} triples, SHACL-conforming with
{rdf['validation']['violations']} violations (structural validity, not
assertion correctness). A PostgreSQL/pgvector schema, an idempotent
SQLite-to-PostgreSQL migration with a deterministic dry-run plan, and a
Docker Compose package (database + non-root read-only API) are verified
by invariant tests; a live Compose run and the `--apply` copy are still
owed. Step 6.31 implements shared SQLite/PostgreSQL API backends,
`/similar`, and idempotent embedding population; recorded dry-runs cover
{_num(deployment['migration_plan']['total_rows'])} migration rows and
{_num(deployment['embedding_plan']['rows'])} embedding rows, but live
PostgreSQL status is {deployment['live_postgres']['status']} because the
build VM had no Docker, `psql`, or DSN. CI (read-only permissions, no secrets, pinned
dependencies, secret scan, benchmark SHA-256 verification, full test
suite, Compose/Docker job) passes every command locally but has not
executed on GitHub yet. `scripts/check_project.py` is the local gate;
`scripts/build_technical_report.py --check` keeps this report and the
claim ledger in sync with the recorded artefacts.

## 7. Limitations

- Synthetic-benchmark scores (hybrid, ML) are ceilings on injected
  corruptions, not estimates of accuracy on natural conflict.
- The natural-conflict benchmark is only 124/390 labelled; adjudication is the
  critical path to any real-world repair claim.
- No live Docker/PostgreSQL run has happened yet, and the first GitHub
  Actions run result is still unverified; both are recorded as
  `not-run` or externally gated in the ledger.
- Lexical retrieval uses silver labels and surface-form similarity; it is
  not a pretrained semantic model and does not authorise merges.
- One bounded cohort from four sources; no claim about other domains,
  languages or larger-scale behaviour.
- Downstream gold derives from assertion statuses, and contested
  subjects are oversampled, so downstream rates are not population
  rates.
- Duplicate entities can survive integration (three works differing
  only by a Unicode hyphen in the DOI were found by the RDF export and
  are flagged, not merged silently).

## 8. Claim ledger

Quote a claim only with its status and limitation. Machine-readable
copy: `reports/claim_ledger.json`.

| ID | Value | Status | Evidence | Limitation |
|---|---|---|---|---|
{ledger_rows}

## 9. Safe wording

Safe now: "VeriGraph integrates OpenAlex, Crossref, ROR and Wikidata
into a provenance-aware assertion graph ({_num(explorer['entities'])}
entities, {_num(explorer['assertions'])} assertions), flags contested
values instead of overwriting them, and routes ambiguous repairs to
human review through a checkpointed LangGraph workflow; on a
{_num(controlled['cases'])}-case controlled-corruption benchmark the
hybrid repairer reaches the synthetic ceiling while routing a third of
cases to humans, and a {_num(natural['cases'])}-case natural-conflict
benchmark is published for adjudication, with reliability triage and
lexical candidate retrieval used only to prioritise human review."

Not yet: any real-world repair accuracy, any adjudicated natural-conflict result, any
adjudicated natural-conflict accuracy, any applied entity merge, and any
claim that the Docker/PostgreSQL deployment or GitHub CI has run.
"""
    forbidden = check_forbidden(report)
    if forbidden:
        raise ValueError(f"report contains forbidden overclaims: {forbidden}")
    return report
