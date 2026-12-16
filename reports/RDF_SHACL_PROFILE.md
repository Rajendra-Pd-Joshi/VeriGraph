# RDF export + SHACL validation profile (Step 6.18)

Snapshot: `verigraph-phase-a-20261215T180352Z` (local SQLite graph,
git-ignored). Export run 2026-12-16 with `scripts/export_rdf.py`, full
graph (no assertion bound), pySHACL `inference="none"`.

## Full-graph result

- Entities exported: 96,696
- Assertions exported (reified `vg:Assertion` nodes): 161,595
  - active 145,554 · contested 1,764 · unknown 14,277
- Direct triples (active assertions only): 145,554
- Total RDF triples: 1,521,787
- Turtle size: 97,851,566 bytes, SHA-256
  `7e49125cbcb89f68015f225ddc893e8b96eab12e89873c891b1c9ec45f87b9ab`
- **SHACL: conforms, 0 violations** across Assertion / SourceRecord /
  Activity / Work shapes.

A bounded 20,000-assertion sample (deterministic, assertion_id order) also
conformed with 0 violations before the full run.

## Finding caught by validation

The first full run reported exactly 3 violations, all
`MaxCountConstraintComponent` on `vg:identifier_doi`. Root cause was two
layers deep:

1. **Export bug (fixed):** internal-id URI minting slugified punctuation,
   collapsing distinct entity ids onto one RDF node. Minting is now
   percent-encoding, which is injective; a regression test covers it.
2. **Real duplicate entities (still in the store):** three works exist
   twice, once with an ASCII-hyphen DOI and once with U+2010 (Unicode
   hyphen) in the DOI — e.g. `10.1038/s42256-019-0055-y` vs the same string
   with U+2010 separators. These are identity-resolution duplicates the
   C1 DOI-format constraint does not catch (its regex accepts any
   non-space suffix). They are preserved as distinct nodes in the export;
   merging them is a repair decision for the constraint/agent layer, not
   something the exporter should do silently. A Unicode-normalisation
   check on identifiers is a concrete follow-up for the constraint engine.

## Interpretation limits

SHACL conformance proves the export is structurally well-formed —
provenance present, status vocabulary respected, exactly one
object-or-literal per assertion, checksum formats valid. It does not prove
the assertions are factually correct; contested and unknown assertions
conform precisely because their status is explicit. Cross-assertion
consistency remains the C1–C8 constraint engine's job
(`docs/CONSTRAINTS.md`, `docs/RDF_SHACL.md`).
