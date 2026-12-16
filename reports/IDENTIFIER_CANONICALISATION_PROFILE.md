# Step 6.26 profile — constraint C9 identifier canonicalisation

**What did not happen:** the canonical graph database was not modified
(it still carries the recorded Phase A C1–C8 table: 8 constraints,
1,362 violations), no identifier was rewritten and no duplicate work
was merged. GitHub main is still Step 6.13 (`68304e6`) and the Step
6.14 push approval is still pending, so this step is local-only like
Steps 6.14–6.25. No LLM calls (no `OPENROUTER_API_KEY` in the runtime
environment).

## Built

- `src/verigraph/constraints.py` — C9 `identifier_canonicalisation`
  (high severity) in the constraint engine, reusing the Step 6.24
  canonicalisers/validators (DOI, ORCID, ISSN, ISSN-L, ROR, OpenAlex,
  Wikidata; ORCID/ISSN checksums). One violation per bad value with the
  proposed canonical form, plus one collision violation per group of
  distinct raw spellings canonicalising to the same identifier.
  Violation ids gain an optional discriminator so several C9 violations
  on one subject stay unique; C1–C8 ids are unchanged.
- `scripts/run_constraints.py` — optional `--out` JSON profile;
  documents the run-against-a-copy rule.
- `reports/identifier_canonicalisation_results.json` — full profile
  from running C1–C9 against a copy of the real graph
  (SHA-256 `72cbb2d544f111ea8f359b0f550278d31d1b20e958cf1fd4d20ea19824997496`).
- `docs/CONSTRAINTS.md` — C9 documented; `tests/test_constraints.py`
  (+3 tests: value violations, collision group with no false positive
  on identical shared raw values, determinism).

## Verified on the real graph (copy)

- 48,334 identifier values checked (DOI 22,219; ROR 15,253; ORCID
  5,347; OpenAlex 2,047; Wikidata 1,653; ISSN 1,336; ISSN-L 479).
- C9 raised 36 violations: 31 Unicode-dash/non-canonical DOIs,
  2 malformed DOIs, 3 collision groups — exactly the three duplicate
  Work entities first found by the RDF export in Step 6.18
  (`10.1038/s42256-019-0055-y`, `10.1038/s42256-019-0088-2`,
  `10.1186/s40965-019-0064-0`, each also stored with U+2010 hyphens).
- Every ORCID, ISSN/ISSN-L, ROR, OpenAlex and Wikidata value was
  already canonical with valid checksums where applicable.
- Regression check: C1–C8 counts on the copy are identical to the
  recorded Phase A profile (C2 882, C3 8, C5 13, C7 403, C8 56;
  C1/C4/C6 zero), so the queue goes 1,362 → 1,398 with C9 alone.

## Limitations

- C9 proposes canonical forms; it does not rewrite identifiers, merge
  the 3 duplicate works, or update the canonical store. That is a
  reviewed repair / versioned rebuild, which would also change the
  recorded violation counts in the deployment and explorer artefacts.
- Canonicalisation covers the seven strong identifier kinds in the
  store; free-text fields (titles, names) are out of scope.
- A canonical-form collision is strong evidence of duplication, not
  proof: the collision violations are review signals like every other
  constraint.
