# Phase A constraints

VeriGraph graph version 0 is checked by eight deterministic constraints:

1. **C1 identifier format** — DOI and ROR identifiers must be well formed.
2. **C2 single-valued conflict** — title, DOI, publication year and work type must not conflict.
3. **C3 selected-work completeness** — selected works need title, year, author and venue assertions.
4. **C4 relationship type** — relationship targets must have compatible entity types.
5. **C5 citation temporal order** — a work must not cite a later-dated work.
6. **C6 provenance required** — every assertion needs source and activity provenance.
7. **C7 affiliation resolution** — affiliation strings need one chosen ROR candidate.
8. **C8 inactive institution** — affiliations should not point to inactive ROR records.

Violations are stored in the graph database with severity, affected assertions, explanation, score and rank. A violation is a review signal, not proof that a source is wrong; taxonomy differences and incomplete metadata remain visible for repair evaluation.
