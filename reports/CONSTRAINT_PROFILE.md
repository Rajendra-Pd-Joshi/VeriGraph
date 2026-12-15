# Constraint profile

Graph version: 0

- Constraints implemented: 8
- Ranked violations: 1,362

Violations by constraint:

- C1 identifier format: 0
- C2 single-valued conflict: 882
- C3 selected-work completeness: 8
- C4 relationship type: 0
- C5 citation temporal order: 13
- C6 provenance required: 0
- C7 affiliation resolution: 403
- C8 inactive institution affiliation: 56

Severity distribution:

- High: 882
- Medium: 424
- Low: 56
- Critical: 0

Interpretation:

- Most C2 violations are OpenAlex/Crossref work-type taxonomy differences, with smaller numbers of title and publication-year conflicts.
- C3 found six selected works without a venue assertion and two without an author assertion.
- C7 contains 403 affiliation strings without a chosen ROR candidate, including 14 with no candidate.
- C1, C4 and C6 passing completely verifies identifier formats, relationship typing and provenance coverage in graph version 0.

Violations are ranked review signals, not proof of source error.
