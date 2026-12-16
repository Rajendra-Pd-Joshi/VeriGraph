# Entity-resolution audit (Step 6.24)

The RDF export (Step 6.18) found three works duplicated by a Unicode
hyphen (U+2010) in the DOI and named a Unicode-normalisation check as a
concrete follow-up. This step generalises that check into a full,
read-only identity audit over the assertion store. It **proposes**
merges; it never applies them. Applying a merge is a separate reviewed
repair, consistent with the invariant that tools propose and humans
decide.

```bash
PYTHONPATH=src .venv/bin/python scripts/audit_entity_resolution.py \
    --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
    --out reports/entity_resolution_results.json
```

## Method

1. **Identifier canonicalisation and validation** (`validate_identifier`)
   for DOI, ORCID, ISSN/ISSN-L, ROR, OpenAlex and Wikidata identifiers:
   Unicode dashes folded to ASCII, resolver prefixes stripped, case
   normalised, ORCID/ISSN hyphenation restored, and ORCID (ISO 7064
   MOD 11-2) and ISSN checksums verified. Issue codes:
   `unicode_dash`, `noncanonical_form`, `malformed`,
   `invalid_checksum`. Resolver-URL storage for ROR/ORCID/OpenAlex is
   this store's documented convention and counts as canonical.
   A malformed or checksum-invalid identifier never links entities.
2. **Strong-identifier components**: entities sharing a canonical strong
   identifier for their type (Work: DOI; Researcher: ORCID; Venue:
   ISSN/ISSN-L; Institution/Funder: ROR; plus OpenAlex/Wikidata ids)
   are unioned into components and classified by name compatibility:
   - `merge_proposal` — names exact after folding, or one missing;
   - `merge_proposal_variant_name` — initial/middle-name expansion,
     hyphen-concatenation ("Yi-nan" / "Yinan"), token-order swaps,
     diminutive prefixes, transliteration (ł, ı, ø, …);
   - `contested_identity` — same strong identifier, incompatible names.
     These are **not** merge candidates: several are source records
     carrying another person's ORCID.
   - `cross_type_role_overlap` — one identifier across entity types
     (e.g. Institution/Funder sharing a ROR id): role overlap, not
     duplication. None occurred in the current snapshot.
   Each merge proposal carries the shared identifiers, both names, a
   recommended survivor (real URI id preferred over synthetic prefixes
   such as `venue:issn:`, then most assertions), and how many assertions
   touch the component.
3. **Crossref funder DOIs** are deliberately *not* strong identifiers:
   the Funder Registry DOI is shared by alias and sub-body records
   (European Union / European Commission / HADEA / CINEA share one), so
   those groups are reported separately as contested-by-design.
4. **Weak name-only collisions** (exact folded name, same type, no shared
   strong identifier) are counted but never proposed: 2,175 researcher
   name groups show how weak name equality is as identity evidence.

## What this does not prove

- A shared strong identifier is evidence, not proof of identity; the
  contested tier exists precisely because sources attach wrong ORCIDs.
- Merge proposals are unreviewed. No entity was merged, and the graph is
  opened read-only (a test asserts the database file is unchanged).
- ISSN-L sharing can mean the same continuing resource in different
  media; a reviewer may keep medium-specific venue records.
- Detection is limited to identifiers present in the store. Entities
  with no strong identifier (most works without DOIs, affiliation
  strings) cannot be linked by this audit, so the duplicate count is a
  lower bound, not a census.

Results on the Phase A snapshot: `reports/ENTITY_RESOLUTION_PROFILE.md`
and machine-readable `reports/entity_resolution_results.json`
(deterministic; the report carries its own SHA-256).
