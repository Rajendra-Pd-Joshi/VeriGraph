# Data source and licence register

This register records the Phase A source decisions. API terms and rate limits must be rechecked before large ingestion runs.

| Source | Phase | Role | Licence / terms decision |
|---|---|---|---|
| OpenAlex | A | Works, authors, institutions, venues, topics, funders | CC0 data. Store, display and redistribute with attribution as good practice. Record snapshot/query version and checksum. |
| Crossref | A | DOI bibliographic metadata, authors, affiliations where deposited, references and funders | Bibliographic metadata is generally reusable. Abstracts may remain publisher/author copyright and are excluded from redistributed benchmark data by default. |
| ROR | A | Canonical research-organisation identifiers, names, locations and relationships | CC0 data. Use as institution authority. Record dump/API version. |
| Wikidata | B | Additional identifiers and statements | CC0 data. Respect API etiquette and query limits when added. |
| ORCID Public API | Optional | Public researcher-record validation | Non-commercial Public API terms. Do not make the benchmark depend on ORCID-only data. Prefer ORCID identifiers already present in OpenAlex/Crossref. |

## Snapshot requirements

Every ingestion run must record:

- source name
- endpoint or dump version
- query/filter parameters
- retrieval timestamp in UTC
- record count
- payload checksum
- licence/terms note
- connector version

Credentials and API keys must never be committed.
