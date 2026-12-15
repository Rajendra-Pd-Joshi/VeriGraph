# Graph version 0 profile

Snapshot: `verigraph-phase-a-20261215T180352Z`

- Entities: 95,043
- Assertions: 146,232
- Source records: 4,846
- Assertions with source and activity provenance: 146,232 (100%)
- Foreign-key violations: 0

Entity types:

- Work: 67,152, including cited works outside the selected cohort
- Institution: 14,929, including ROR relationship targets
- Researcher: 9,309
- Venue: 1,172
- AffiliationString: 1,144
- Funder: 790
- Topic: 547

Assertion statuses:

- Active: 130,191
- Unknown: 14,277
- Contested: 1,764

Contested assertions cover 801 works: 1,602 work-type assertions, 86 title assertions and 76 publication-year assertions. Most work-type conflicts reflect source taxonomy differences rather than proven errors, so they are preserved for constraint analysis instead of being silently normalised away.

The local SQLite graph is generated under the ignored snapshot directory. Code, schema documentation and this profile are version-controlled.
