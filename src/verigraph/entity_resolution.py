"""Entity-resolution audit: duplicate detection and merge proposals.

Step 6.24. The RDF export (Step 6.18) found three works duplicated by a
Unicode hyphen in the DOI and named a Unicode-normalisation check as a
concrete follow-up. This module generalises that check into a full,
read-only identity audit over the assertion store:

1. **Identifier canonicalisation and validation** for DOI, ORCID, ISSN,
   ROR, OpenAlex and Wikidata identifiers, including ORCID/ISSN checksum
   validation and detection of non-canonical forms (Unicode dashes,
   resolver prefixes, case, missing hyphenation).
2. **Strong-identifier components**: entities linked by a shared canonical
   strong identifier (union-find), classified by name compatibility into
   merge proposals (exact/missing name), variant-name proposals, or
   contested identities that must not be merged without human review.
3. **Weak name-only groups**: exact normalised-name collisions with no
   shared strong identifier, counted but never proposed as merges --
   common researcher names make name equality weak evidence.
4. **Cross-type identifier sharing** (e.g. an Institution and a Funder
   sharing a ROR id) reported as role overlap, not duplication.

The audit never writes to the graph. Consistent with the project
invariant that tools propose and humans decide, it emits ranked,
evidence-backed merge *proposals* with a recommended survivor; applying
a merge is a separate, reviewed repair step. A shared identifier is
evidence, not proof: Crossref funder DOIs, for example, are shared by
alias and sub-body records, so funder-DOI groups are classified as
contested identities requiring review rather than merge proposals.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# Unicode dash-like code points seen in source metadata (U+2010 hyphen is
# the one found in DOIs by Step 6.18).
_DASHES = "‐‑‒–—―−"
_DASH_TABLE = {ord(ch): "-" for ch in _DASHES}

STRONG_KINDS = ("doi", "orcid", "issn", "issn_l", "ror", "openalex", "wikidata")
# Kinds whose sharing is strong identity evidence for a given entity type.
# Funder DOIs are excluded: the Crossref Funder Registry DOI is shared by
# alias/sub-body records, so those groups need human review (see module
# docstring). ISSN-L is the linking ISSN: venues sharing it are the same
# continuing resource in different media, which is a merge candidate but
# flagged so a reviewer can keep medium-specific records if desired.
_STRONG_BY_TYPE: dict[str, set[str]] = {
    "Work": {"doi", "openalex"},
    "Researcher": {"orcid", "openalex"},
    "Venue": {"issn", "issn_l", "openalex"},
    "Institution": {"ror", "openalex"},
    "Funder": {"ror", "openalex"},
    "WikidataEntity": {"wikidata"},
    "Topic": {"openalex"},
    "AffiliationString": set(),
}

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
_ISSN_RE = re.compile(r"^\d{4}-\d{3}[\dX]$")
_ROR_RE = re.compile(r"^[0-9a-z]{9}$")
_OPENALEX_RE = re.compile(r"^[A-Z]\d+$")
_WIKIDATA_RE = re.compile(r"^Q\d+$")


def _fold_dashes(value: str) -> str:
    return unicodedata.normalize("NFKC", value).translate(_DASH_TABLE)


def canonical_doi(value: str) -> str:
    """Canonical DOI: lowercase, ASCII hyphens, no resolver/scheme prefix."""
    text = _fold_dashes(value.strip().lower())
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        text = text.removeprefix(prefix)
    return text.strip()


def canonical_orcid(value: str) -> str:
    """Canonical ORCID iD in hyphenated form, without the resolver URL."""
    text = _fold_dashes(value.strip())
    text = re.sub(r"^https?://orcid\.org/", "", text, flags=re.I)
    digits = re.sub(r"[^0-9Xx]", "", text).upper()
    if len(digits) == 16:
        return "-".join(digits[i : i + 4] for i in range(0, 16, 4))
    return text


def orcid_checksum_valid(value: str) -> bool:
    """ISO 7064 MOD 11-2 checksum over the first 15 digits."""
    digits = canonical_orcid(value).replace("-", "")
    if len(digits) != 16 or not digits[:15].isdigit():
        return False
    total = 0
    for ch in digits[:15]:
        total = (total + int(ch)) * 2
    check = (12 - (total % 11)) % 11
    return digits[15] == ("X" if check == 10 else str(check))


def canonical_issn(value: str) -> str:
    """Canonical ISSN in hyphenated form."""
    digits = re.sub(r"[^0-9Xx]", "", _fold_dashes(value.strip())).upper()
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:]}"
    return value.strip()


def issn_checksum_valid(value: str) -> bool:
    digits = canonical_issn(value).replace("-", "")
    if len(digits) != 8 or not digits[:7].isdigit():
        return False
    total = sum(int(ch) * (8 - i) for i, ch in enumerate(digits[:7]))
    check = (11 - (total % 11)) % 11
    return digits[7] == ("X" if check == 10 else str(check))


def canonical_ror(value: str) -> str:
    text = _fold_dashes(value.strip().lower())
    return re.sub(r"^https?://ror\.org/", "", text).rstrip("/")


def canonical_openalex(value: str) -> str:
    text = _fold_dashes(value.strip())
    text = re.sub(r"^https?://openalex\.org/", "", text, flags=re.I)
    return text.rstrip("/").upper()


def canonical_wikidata(value: str) -> str:
    text = _fold_dashes(value.strip())
    text = re.sub(r"^https?://www\.wikidata\.org/(wiki|entity)/", "", text, flags=re.I)
    return text.rstrip("/").upper()


_CANONICALISERS = {
    "doi": canonical_doi,
    "orcid": canonical_orcid,
    "issn": canonical_issn,
    "issn_l": canonical_issn,
    "ror": canonical_ror,
    "openalex": canonical_openalex,
    "wikidata": canonical_wikidata,
}
_FORMATS = {
    "doi": _DOI_RE,
    "orcid": _ORCID_RE,
    "issn": _ISSN_RE,
    "issn_l": _ISSN_RE,
    "ror": _ROR_RE,
    "openalex": _OPENALEX_RE,
    "wikidata": _WIKIDATA_RE,
}
_CHECKSUMS = {"orcid": orcid_checksum_valid, "issn": issn_checksum_valid,
              "issn_l": issn_checksum_valid}


def validate_identifier(kind: str, raw: str) -> tuple[str, list[str]]:
    """Return (canonical form, issue codes) for one identifier value.

    Issue codes: ``unicode_dash``, ``noncanonical_form``, ``malformed``,
    ``invalid_checksum``. An empty list means the stored value is already
    the canonical, well-formed form.
    """
    canonical = _CANONICALISERS[kind](raw)
    issues: list[str] = []
    if any(ch in raw for ch in _DASHES):
        issues.append("unicode_dash")
    if raw.strip() != canonical and not (
        # Resolver-URL storage is the documented convention for ROR,
        # ORCID and OpenAlex ids in this store, so it is canonical here.
        kind in {"ror", "orcid", "openalex"}
        and raw.strip().rstrip("/") in {
            f"https://ror.org/{canonical}",
            f"https://orcid.org/{canonical}",
            f"https://openalex.org/{canonical}",
        }
    ):
        issues.append("noncanonical_form")
    if not _FORMATS[kind].match(canonical):
        issues.append("malformed")
    elif kind in _CHECKSUMS and not _CHECKSUMS[kind](canonical):
        issues.append("invalid_checksum")
    return canonical, issues


_TRANSLITERATE = {
    ord("ł"): "l", ord("Ł"): "L", ord("ı"): "i", ord("đ"): "d", ord("Đ"): "D",
    ord("ø"): "o", ord("Ø"): "O", ord("æ"): "ae", ord("Æ"): "AE",
    ord("œ"): "oe", ord("Œ"): "OE", ord("ß"): "ss", ord("þ"): "th",
    ord("ð"): "d",
}


def normalize_name(name: str | None) -> str:
    """Fold a display name for comparison: entities, dashes, accents, case."""
    if not name:
        return ""
    text = html.unescape(_fold_dashes(name))
    text = text.replace("&", " and ").translate(_TRANSLITERATE)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def name_compatibility(names: list[str | None]) -> str:
    """Classify a set of names: exact | missing | variant | incompatible.

    ``variant`` covers initial/middle-name expansion ("Otto Lange" vs
    "Otto A. Lange") and token-subset forms, which are compatible with
    one identity but are not string equality.
    """
    normalised = {normalize_name(n) for n in names if normalize_name(n)}
    if not normalised:
        return "missing"
    if len(normalised) == 1:
        return "exact"
    # Hyphen/space concatenation variants: "Yi-nan Liu" vs "Yinan Liu".
    if len({n.replace(" ", "") for n in normalised}) == 1:
        return "variant"
    token_lists = [n.split() for n in normalised]
    # Token-order swaps: "Saida El Mendili" vs "Mendili Saida El" forms.
    if len({frozenset(tokens) for tokens in token_lists}) == 1:
        return "variant"

    def token_matches(a: str, b: str) -> bool:
        if a == b:
            return True
        if len(a) == 1 or len(b) == 1:  # initial for a full token
            return a[0] == b[0]
        # Diminutive/prefix forms: "Chris" vs "Christopher".
        return min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a))

    def compatible(a: list[str], b: list[str]) -> bool:
        # Every token of the shorter form must match a distinct token of
        # the longer, and at least one long token must match exactly --
        # so "Dieter Fensel" vs "Anna Fensel" stays incompatible.
        shorter, longer = sorted((a, b), key=len)
        used: set[int] = set()
        exact_long = False
        for token in shorter:
            match = next(
                (i for i, other in enumerate(longer)
                 if i not in used and token_matches(token, other)),
                None,
            )
            if match is None:
                return False
            used.add(match)
            if token == longer[match] and len(token) > 2:
                exact_long = True
        return exact_long

    reference = token_lists[0]
    if all(compatible(reference, tokens) for tokens in token_lists[1:]):
        return "variant"
    return "incompatible"


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _survivor(entity_ids: list[str], degree: Counter) -> str:
    """Recommend a merge survivor: real URI id, then most assertions."""

    def rank(entity_id: str) -> tuple[int, int, str]:
        synthetic = 0 if entity_id.startswith("https://") else 1
        return (synthetic, -degree.get(entity_id, 0), entity_id)

    return min(entity_ids, key=rank)


def audit_entity_resolution(db_path: Path, *, example_cap: int = 10) -> dict[str, Any]:
    """Run the read-only audit and return a JSON-serialisable report."""
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        entities = {
            entity_id: (entity_type, name, json.loads(identifiers))
            for entity_id, entity_type, name, identifiers in connection.execute(
                "SELECT entity_id, entity_type, canonical_name, identifiers_json "
                "FROM entities"
            )
        }
        degree: Counter = Counter()
        assertion_total = 0
        for subject_id, object_id in connection.execute(
            "SELECT subject_id, object_id FROM assertions"
        ):
            assertion_total += 1
            degree[subject_id] += 1
            if object_id:
                degree[object_id] += 1
    finally:
        connection.close()

    # 1. Identifier quality + canonical strong-identifier index.
    quality: dict[str, Counter] = defaultdict(Counter)
    strong_index: dict[tuple[str, str], set[str]] = defaultdict(set)
    contested_index: dict[tuple[str, str], set[str]] = defaultdict(set)
    for entity_id, (entity_type, _name, identifiers) in entities.items():
        for kind in STRONG_KINDS:
            raw_values = identifiers.get(kind)
            if raw_values is None:
                continue
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            for raw in raw_values:
                canonical, issues = validate_identifier(kind, str(raw))
                quality[kind]["values"] += 1
                for issue in issues:
                    quality[kind][issue] += 1
                if "malformed" in issues or "invalid_checksum" in issues:
                    continue  # never link on a broken identifier
                if kind in _STRONG_BY_TYPE.get(entity_type, set()):
                    strong_index[(kind, canonical)].add(entity_id)
                elif kind == "doi" and entity_type == "Funder":
                    contested_index[(kind, canonical)].add(entity_id)

    # 2. Strong-identifier components (union-find over shared ids).
    union_find = _UnionFind()
    linking: dict[str, set[str]] = defaultdict(set)  # entity -> "kind:value"
    for (kind, canonical), members in strong_index.items():
        if len(members) < 2:
            continue
        ordered = sorted(members)
        for member in ordered:
            linking[member].add(f"{kind}:{canonical}")
        for other in ordered[1:]:
            union_find.union(ordered[0], other)
    components: dict[str, list[str]] = defaultdict(list)
    for entity_id in linking:
        components[union_find.find(entity_id)].append(entity_id)

    proposals: list[dict[str, Any]] = []
    tier_counts: Counter = Counter()
    for members in components.values():
        members.sort()
        types = sorted({entities[m][0] for m in members})
        names = [entities[m][1] for m in members]
        compatibility = name_compatibility(names)
        if len(types) > 1:
            tier = "cross_type_role_overlap"
        elif compatibility in {"exact", "missing"}:
            tier = "merge_proposal"
        elif compatibility == "variant":
            tier = "merge_proposal_variant_name"
        else:
            tier = "contested_identity"
        tier_counts[tier] += 1
        proposals.append(
            {
                "tier": tier,
                "entity_types": types,
                "entity_ids": members,
                "names": names,
                "name_compatibility": compatibility,
                "shared_identifiers": sorted(
                    {link for m in members for link in linking[m]}
                ),
                "recommended_survivor": (
                    _survivor(members, degree)
                    if tier.startswith("merge_proposal")
                    else None
                ),
                "assertions_touching": sum(degree.get(m, 0) for m in members),
            }
        )
    proposals.sort(key=lambda p: (p["tier"], p["entity_ids"]))

    # 3. Contested-by-design groups (Crossref funder DOI aliases).
    contested_groups = [
        {
            "identifier": f"{kind}:{canonical}",
            "entity_ids": sorted(members),
            "names": [entities[m][1] for m in sorted(members)],
            "name_compatibility": name_compatibility(
                [entities[m][1] for m in sorted(members)]
            ),
        }
        for (kind, canonical), members in sorted(contested_index.items())
        if len(members) > 1
    ]

    # 4. Weak name-only collisions: counted, never proposed.
    in_component = {m for members in components.values() for m in members}
    name_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for entity_id, (entity_type, name, _ids) in entities.items():
        normalised = normalize_name(name)
        if normalised:
            name_groups[(entity_type, normalised)].append(entity_id)
    weak_by_type: Counter = Counter()
    for (entity_type, _normalised), members in name_groups.items():
        if len(members) > 1 and not any(m in in_component for m in members):
            weak_by_type[entity_type] += 1

    merge_tiers = {"merge_proposal", "merge_proposal_variant_name"}
    report: dict[str, Any] = {
        "entities": len(entities),
        "assertions": assertion_total,
        "entity_types": dict(sorted(Counter(t for t, _, _ in entities.values()).items())),
        "identifier_quality": {
            kind: dict(sorted(counts.items()))
            for kind, counts in sorted(quality.items())
        },
        "strong_identifier_components": sum(tier_counts.values()),
        "components_by_tier": dict(sorted(tier_counts.items())),
        "entities_in_merge_proposals": sum(
            len(p["entity_ids"]) for p in proposals if p["tier"] in merge_tiers
        ),
        "assertions_touching_merge_proposals": sum(
            p["assertions_touching"] for p in proposals if p["tier"] in merge_tiers
        ),
        "contested_funder_doi_groups": len(contested_groups),
        "weak_name_only_groups_by_type": dict(sorted(weak_by_type.items())),
        "proposals": proposals,
        "contested_funder_doi_examples": contested_groups[:example_cap],
        "limitations": [
            "Proposals only: no entity was merged and the graph was opened "
            "read-only. Applying a merge is a separate reviewed repair.",
            "A shared strong identifier is evidence, not proof of identity; "
            "contested-identity and funder-DOI groups need human review.",
            "Name-only collisions are counted, not proposed: common "
            "researcher names make name equality weak evidence.",
            "ISSN-L sharing can mean the same continuing resource in "
            "different media; a reviewer may keep medium-specific venues.",
            "Duplicate detection is limited to identifiers present in the "
            "store; entities with no strong identifier cannot be linked "
            "by this audit.",
        ],
    }
    payload = json.dumps(report, sort_keys=True, ensure_ascii=False)
    report["report_sha256"] = hashlib.sha256(payload.encode()).hexdigest()
    return report


def write_report(db_path: Path, output_path: Path) -> dict[str, Any]:
    report = audit_entity_resolution(db_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report
