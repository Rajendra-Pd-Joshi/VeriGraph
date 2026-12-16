# RDF export and SHACL validation (Step 6.18)

## Why

The SQLite assertion store is the system of record, but it is not an
interchange format. This step exports the graph as RDF/Turtle with
assertion-level provenance intact, and validates the export against SHACL
shapes that encode the store's structural invariants. That makes VeriGraph
consumable by standard semantic-web tooling (SPARQL engines, SHACL
validators, triple stores) without losing the contested/unknown distinction
that the whole project exists to preserve.

## Export model

- **Reified assertions.** Every assertion becomes a `vg:Assertion` node with
  `vg:subject`, `vg:predicate`, exactly one of `vg:object` /
  `vg:literalValue`, `vg:status` (`active` / `contested` / `unknown`),
  optional `vg:confidence`, and PROV-O provenance:
  `prov:wasDerivedFrom` → `vg:SourceRecord` (source, external id, payload
  SHA-256, retrieval time) and `prov:wasGeneratedBy` → `prov:Activity`
  (activity type, agent, start time).
- **Direct triples only for active assertions.** A plain-triple consumer
  sees the current best view; contested values never appear as settled
  facts. They remain fully visible as reified nodes for audit and repair.
- **Entities** keep dereferenceable source URIs (OpenAlex, ROR, Wikidata…)
  where they have them; internal ids are minted under
  `https://verigraph.example.org/entity/`. Types map to `vg:Work`,
  `vg:Researcher`, `vg:Institution`, …; identifiers export as
  `vg:identifier_<scheme>` literals (doi, orcid, ror, issn, …).
- **Predicates** reuse `dcterms:title`, `dcterms:date`, `dcterms:language`,
  `rdfs:label` and `owl:sameAs` where they fit; the rest map to a `vg:`
  camelCase term. Unknown predicates fall back to `vg:<camelCase>` instead
  of being dropped, so a new source predicate degrades gracefully.
  `publication_year` / `inception` / `established` literals are typed
  `xsd:integer` when they parse.

## SHACL shapes

`schemas/verigraph_shapes.ttl` (embedded copy in
`src/verigraph/rdf_export.py`; a test asserts shape-count parity):

- `vg:AssertionShape` — exactly one subject and predicate (IRIs), status in
  the three-value vocabulary, confidence within [0, 1], mandatory source and
  activity provenance, and `sh:xone` enforcing exactly one of object /
  literal value.
- `vg:SourceRecordShape` — source, external id, 64-hex payload SHA-256,
  generating activity.
- `vg:ActivityShape` — activity type and associated agent.
- `vg:WorkShape` — at most one DOI identifier per work.

SHACL checks **structural** invariants per node. It deliberately does not
duplicate the C1–C8 constraint engine (`docs/CONSTRAINTS.md`), which checks
cross-assertion semantics SHACL Core cannot express: single-valued
conflicts, citation temporal order, relationship target types, affiliation
resolution. The two layers are complementary: SHACL proves the export is
well-formed; C1–C8 judge whether the content is consistent.

## Run

```bash
PYTHONPATH=src .venv/bin/python scripts/export_rdf.py \
  --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
  --out-dir data/rdf-full            # full graph
  # --max-assertions 20000          # deterministic bounded sample
```

Outputs `verigraph.ttl`, `verigraph_shapes.ttl` and
`rdf_validation_report.json` (counts, conformance, violations by SHACL
component, TTL SHA-256). Generated RDF is git-ignored; the code, shapes and
profile report are version-controlled.

## Limitations

- The `vg:` vocabulary is a project-local namespace
  (`https://verigraph.example.org/vocab#`), not a published ontology;
  alignment to schema.org / BIBFRAME / FaBiO is future work.
- Evidence JSON attached to assertions is not yet exported as RDF; it stays
  in the assertion store.
- SHACL conformance proves structural well-formedness of the export, not
  factual correctness of the underlying assertions — contested assertions
  conform precisely because their status is explicit.
- Validation uses pySHACL with `inference="none"`; no RDFS/OWL entailment
  is applied before checking.
