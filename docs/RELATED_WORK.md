# Related work and positioning (Step 6.33)

## Conservative positioning

VeriGraph does **not** claim a new data-fusion algorithm, a new truth-
discovery model, a new entity-resolution method, a new agent framework,
or state-of-the-art knowledge-graph repair. Its contribution is an
integrated, evidence-audited engineering system and evaluation protocol
for scholarly metadata: assertion-level provenance, deterministic
constraints, reliability/corroboration-aware abstention, LangGraph human
interrupt/resume, controlled-corruption and natural-conflict benchmarks,
and a claim ledger that labels synthetic, silver-labelled, unlabelled,
mock-tested and not-run results separately.

## Data integration, fusion and truth discovery

Classic data fusion studies how to combine conflicting values from
multiple sources rather than merely collecting them (Bleiholder and
Naumann, 2009). Source-dependence and truth-discovery work shows why
agreement is not independent evidence when sources copy one another
(Dong, Berti-Equille and Srivastava, 2009; Li et al., 2016). VeriGraph
uses a deliberately simpler hand-set reliability/corroboration policy:
it is an auditable abstention mechanism, not a learned truth-discovery
model, and its synthetic misleading-evidence improvement must not be
read as superiority over the truth-discovery literature.

## Entity resolution

Record linkage begins with probabilistic matching (Fellegi and Sunter,
1969) and modern data-matching pipelines separate blocking, comparison,
classification and evaluation (Christen, 2012). VeriGraph's strong-
identifier components, variant-name groups and lexical-hash retrieval
are candidate-generation/audit tools. They do not apply merges, do not
learn a matcher, and their silver labels come from shared identifiers,
so they are not comparable to supervised entity-resolution benchmarks.

## Knowledge graphs, provenance and validation

Knowledge-graph surveys emphasise acquisition, refinement, quality and
evolution as distinct problems (Hogan et al., 2021; Paulheim, 2017).
VeriGraph represents claims as reified assertions with PROV-style source
and activity lineage, exports RDF, and validates structure with SHACL.
SHACL conformance proves shape compliance, not factual correctness.
Likewise, provenance records where a claim came from; Step 6.27 shows
that misleading provenance can actively harm repair unless reliability
and corroboration are modelled.

## LLM agents, retrieval and faithfulness

ReAct and Reflexion show how language models can interleave reasoning,
actions and feedback (Yao et al., 2023; Shinn et al., 2023), while RAG
grounds generation in retrieved evidence (Lewis et al., 2020). VeriGraph
uses LangGraph for explicit state, conditional routing, checkpointing
and human interrupt/resume rather than free-form autonomous writing.
Guardrails and deterministic validators constrain the agent, but the
live LLM-only baseline trails rule/hybrid repair on the synthetic test split; no claim is made that
the hybrid beats an LLM, that provenance reduces hallucination in live
models, or that model choice/cost trade-offs are known.

## Scholarly infrastructure

OpenAlex, Crossref, ROR and Wikidata provide complementary identifiers
and metadata, but their overlap creates title, year, type, affiliation
and institution conflicts. VeriGraph treats missingness and disagreement
as evidence to preserve, not noise to overwrite. ORCID's public API is
not a redistributable benchmark dependency because of its non-commercial
terms; ORCID identifiers already present in other sources are used only
as identifiers.

## What is and is not novel

**Defensible contribution:** a reproducible end-to-end prototype that
connects heterogeneous scholarly sources to provenance-bearing
assertions, constraint violations, reliability-aware repair/abstention,
human review, downstream QA behaviour, RDF/SHACL export, lexical
candidate retrieval, SQLite/PostgreSQL API parity code, and an explicit
evidence/claim audit.

**Not claimed:** first system of its kind, novel fusion/truth-discovery
theory, learned entity resolution, pretrained semantic embeddings,
real-world repair accuracy, live LLM superiority, adjudicated natural-
conflict accuracy, applied merges, or verified live deployment/CI.

## Selected references

- Bleiholder, J. and Naumann, F. (2009). Data fusion. *ACM Computing Surveys*.
- Christen, P. (2012). *Data Matching*. Springer.
- Dong, X. L., Berti-Equille, L. and Srivastava, D. (2009). Integrating
  conflicting data: the role of source dependence. *PVLDB*.
- Fellegi, I. P. and Sunter, A. B. (1969). A theory for record linkage.
  *Journal of the American Statistical Association*.
- Hogan, A. et al. (2021). Knowledge graphs. *ACM Computing Surveys*.
- Lewis, P. et al. (2020). Retrieval-augmented generation for knowledge-
  intensive NLP tasks. *NeurIPS*.
- Li, Y. et al. (2016). A survey on truth discovery. *SIGKDD Explorations*.
- Paulheim, H. (2017). Knowledge graph refinement: a survey of approaches
  and evaluation methods. *Semantic Web*.
- Shinn, N. et al. (2023). Reflexion. *NeurIPS*.
- Yao, S. et al. (2023). ReAct. *ICLR*.
- W3C. PROV-O and SHACL recommendations.
