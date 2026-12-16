# Entity-resolution audit profile (Step 6.24)

Snapshot: `verigraph-phase-a-20261215T180352Z` (local SQLite graph,
git-ignored), opened read-only. Run 2026-12-16 with
`scripts/audit_entity_resolution.py`. Machine-readable report:
`reports/entity_resolution_results.json`, SHA-256 of the report payload
`7f0da739d2a17337729cb6409970c33a41209f3bc2af7fb9abdf74c418d67ef7`.
Method and limits: `docs/ENTITY_RESOLUTION.md`. **No entity was merged;
these are proposals for human review.**

## Identifier quality

| Kind | Values | Findings |
|---|---:|---|
| DOI | 22,219 | 31 with Unicode dashes (non-canonical), 2 malformed |
| ORCID | 5,347 | all checksum-valid |
| ISSN | 1,341 | all checksum-valid |
| ISSN-L | 479 | all checksum-valid |
| ROR | 15,253 | no issues |
| OpenAlex | 2,047 | no issues |
| Wikidata | 1,653 | no issues |

The 2 malformed DOIs store the DOI twice, space-separated
(e.g. `10.1016/j.procs.2019.06.110 10.1016/j.procs.2019.06.110`), in both
the entity id and the identifier — a source-ingestion defect the C1
DOI-format constraint also misses, because its regex accepts any
non-space suffix only after the first token.

## Duplicate components (shared canonical strong identifier)

1,544 components covering the graph's 96,696 entities / 161,595
assertions:

| Tier | Components | Breakdown |
|---|---:|---|
| Merge proposal (exact/missing name) | 1,403 | Researcher 1,029 · Venue 371 · Work 3 |
| Merge proposal (variant name) | 122 | Researcher 116 · Venue 6 |
| Contested identity (incompatible names) | 19 | Researcher 16 · Venue 3 |

Merge proposals cover 3,053 entities and 5,783 assertions. The dominant
pattern is cross-source duplication the integration layer did not
reconcile: a researcher as both an OpenAlex author and an
`https://orcid.org/…` entity (1,161 shared ORCIDs), and a venue as both
an OpenAlex source and a `venue:issn:…` entity (547 shared ISSNs). The
3 work components are the Unicode-hyphen DOI duplicates first found by
the RDF export — now detected directly, with the canonical DOI as the
linking evidence.

The 19 contested identities are the audit's most important output:
shared identifier, incompatible names. Some are spelling variants a
reviewer can accept ("Giogo"/"Diogo De Carvalho Bezerra"), but several
are plainly different people sharing one ORCID in the source data
(e.g. "Kostadin Damevski" / "Yashasvi Jain", "Dieter Fensel" /
"Anna Fensel", "Binru Zhao" / "Xiangwei Zhao"). Merging on identifier
equality alone would have fused them; the name-compatibility tier is
what prevents that.

Separately, 18 Crossref funder-DOI groups are contested by design
(alias/sub-body records sharing a Funder Registry DOI, e.g. the
8-record NSFC group and the 5-record European Union group) and are not
proposed as merges.

## Weak name-only collisions (counted, never proposed)

Exact folded-name groups with no shared strong identifier: Researcher
2,175 · Funder 131 · Institution 36 · Work 11 · AffiliationString 11 ·
WikidataEntity 3 · Venue 2. The researcher count is the point: name
equality alone would generate thousands of false merges.

## Interpretation limits

Proposals are unreviewed and the duplicate count is a lower bound —
entities without a strong identifier cannot be linked by this audit.
ISSN-L venue proposals may be medium-specific records a reviewer keeps
separate. Nothing here is an accuracy claim; it is a measured inventory
of identity debt in the integrated graph, ranked for human review.
