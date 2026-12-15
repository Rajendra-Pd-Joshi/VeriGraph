# Phase A cohort query

Status: defined in Step 6.2. No snapshot has been fetched yet.

Machine-readable definition: `config/cohort_query.json`.

## Cohort

- Target: 1,200 scholarly works.
- Publication years: 2018–2025.
- Language: English.
- Work types: article, conference paper and preprint.
- Retracted works excluded.
- Four equal strata of 300 works:
  1. Data engineering and integration
  2. Database systems
  3. Knowledge graphs
  4. Trustworthy AI and agents

OpenAlex is the seed source. Each stratum retrieves at most 2,000 candidates with cursor pagination. Candidates are deduplicated by OpenAlex ID and ranked deterministically by `sha256("verigraph-phase-a-v1:" + openalex_id)`. Selection prefers works with institution assertions, targets an 80/20 DOI/no-DOI mix when the pool permits, and preserves year/type diversity. Any shortfall must be recorded in the snapshot manifest rather than silently filled from another definition.

## Cross-source expansion

- Crossref records are fetched by DOI for selected works that have one.
- Crossref `abstract` is not selected or redistributed.
- ROR records are fetched for institution ROR IDs found in OpenAlex/Crossref.
- Unresolved affiliation strings may be sent to ROR's affiliation matcher; a `chosen:true` result is a candidate match, not ground truth.
- ORCID is not queried as a benchmark dependency.

## Reproducibility

The snapshot, not a later live API response, is the benchmark input. Every fetch writes a manifest containing the exact redacted request templates/parameters, timestamps, page and record counts, file sizes, SHA-256 checksums, licence notes, connector version and failures. Contact emails and credentials are supplied through the environment and redacted from manifests.
