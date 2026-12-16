# Constraints

VeriGraph graph version 0 was checked by eight deterministic Phase A
constraints (C1–C8). Step 6.26 adds C9 to the engine.

1. **C1 identifier format** — DOI and ROR identifiers must be well formed.
2. **C2 single-valued conflict** — title, DOI, publication year and work type must not conflict.
3. **C3 selected-work completeness** — selected works need title, year, author and venue assertions.
4. **C4 relationship type** — relationship targets must have compatible entity types.
5. **C5 citation temporal order** — a work must not cite a later-dated work.
6. **C6 provenance required** — every assertion needs source and activity provenance.
7. **C7 affiliation resolution** — affiliation strings need one chosen ROR candidate.
8. **C8 inactive institution** — affiliations should not point to inactive ROR records.
9. **C9 identifier canonicalisation** (Step 6.26) — every stored strong
   identifier (DOI, ORCID, ISSN, ISSN-L, ROR, OpenAlex, Wikidata) must be
   in canonical form, validated with the Step 6.24 canonicalisers
   including ORCID/ISSN checksums; and distinct raw spellings must not
   collide on one canonical identifier.

Violations are stored in the graph database with severity, affected assertions, explanation, score and rank. A violation is a review signal, not proof that a source is wrong; taxonomy differences and incomplete metadata remain visible for repair evaluation.

## C9 identifier canonicalisation

C1's regexes accept any non-space DOI suffix, so a DOI stored with a
Unicode hyphen (U+2010) passed C1 while minting a second Work entity
for the same paper — found by the RDF export (Step 6.18) and audited in
Step 6.24. C9 closes that gap inside the ranked violation queue:

- One violation per non-canonical, malformed or bad-checksum identifier
  value, with the proposed canonical form in the explanation. Stored
  identifiers are never rewritten by the engine.
- One collision violation per group of distinct raw spellings that
  canonicalise to the same identifier, listing the spellings and the
  entities carrying them.
- Identical raw values shared by several entities are not C9
  violations: shared-identifier duplicate detection is the
  entity-resolution audit's merge-proposal territory (Step 6.24).
- Resolver-URL storage (`https://orcid.org/…`, `https://ror.org/…`,
  `https://openalex.org/…`) is the documented convention in this store
  and counts as canonical.

Run against a copy of the real graph (the engine rewrites the
constraints/violations tables, so the recorded Phase A table is left
untouched), C9 checked 48,334 identifier values and raised 36
violations: 31 Unicode-dash DOIs, 2 malformed DOIs, and 3 collision
groups — exactly the three duplicate works from Step 6.18. All ORCID,
ISSN, ROR, OpenAlex and Wikidata values were already canonical, and the
C1–C8 counts were unchanged (882/8/13/403/56), taking the queue from
1,362 to 1,398 on the copy. Machine-readable results:
`reports/identifier_canonicalisation_results.json`; profile:
`reports/IDENTIFIER_CANONICALISATION_PROFILE.md`.

Applying C9 to the canonical store (and rewriting the 31 DOIs or
merging the 3 duplicate works) is a reviewed repair / versioned
rebuild step, not something the constraint engine does silently.
