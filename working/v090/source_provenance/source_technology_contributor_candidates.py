"""A005: fail-closed source-defined technology identity candidates, not active contributors.

Only an assignment container whose complete named brace ancestry is exactly
``technologies = { <technology_id> = { <factory-efficiency key> = ... } }`` in a
``common/technologies/*.txt`` file identifies a technology candidate. Assignments
nested deeper (for example inside ``on_research_complete``, ``ai_will_do``,
``sub_technologies`` or any condition block) and every other shape stay
unresolved. No completion, country ownership, DLC, trigger truth, research
timing or modifier execution is inferred.
"""
import re
from collections import Counter

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES

CLASSIFICATION = "NON_AUTHORITATIVE_TECHNOLOGY_CONTRIBUTOR_CANDIDATES"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
FACTORY_EFFICIENCY_KEYS = frozenset((
    "production_factory_max_efficiency_factor",
    "production_factory_efficiency_gain_factor",
    "production_factory_start_efficiency_factor",
))
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RESERVED = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | {"technologies", "modifier"}


def build_technology_candidates(roles):
    if (not isinstance(roles, dict) or roles.get("classification") != ROLE_CLASSIFICATION
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    rows = []
    for row in roles["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must be unresolved")
        if row.get("source_domain") != "common/technologies":
            continue
        brace = row["brace_path"]
        if not isinstance(brace, list) or any(
                not isinstance(b, dict) or type(b.get("opening_line")) is not int
                or b["opening_line"] < 1 for b in brace):
            raise ValueError("invalid brace ancestry")
        keys = row["modifier_keys"]
        if not isinstance(keys, list) or not keys or any(not isinstance(k, str) for k in keys):
            raise ValueError("invalid modifier keys")
        names = [b.get("name") for b in brace]
        candidate, reason = None, "TECHNOLOGY_STRUCTURE_UNRESOLVED"
        if not row["path"].endswith(".txt"):
            reason = "TECHNOLOGY_FILE_UNSUPPORTED"
        elif row.get("structural_role_hint") in ("UNRESOLVED_SCOPE", "UNRESOLVED_TOP_LEVEL"):
            reason = "TECHNOLOGY_SCOPE_UNRESOLVED"
        elif not set(keys) <= FACTORY_EFFICIENCY_KEYS:
            reason = "NON_FACTORY_EFFICIENCY_KEY_PRESENT"
        elif (len(names) == 2 and names[0] == "technologies" and isinstance(names[1], str)
                and _IDENTIFIER.match(names[1]) and names[1] not in _RESERVED):
            candidate = {"technology_id": names[1], "payload_kind": "technology_body"}
            reason = "LEXICAL_TECHNOLOGY_DECLARATION_CANDIDATE"
        rows.append({
            "path": row["path"], "file_sha256": row["file_sha256"],
            "brace_path": brace, "site_indices": row["site_indices"],
            "modifier_keys": sorted(keys), "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED",
        })
    rows.sort(key=lambda r: (r["path"], tuple(b["opening_line"] for b in r["brace_path"])))
    ids = [r["candidate"]["technology_id"] for r in rows if r["candidate"]]
    duplicates = sorted(i for i, n in Counter(ids).items() if n > 1)
    if duplicates:
        # The same technology ID declared more than once cannot be an exact identity.
        for r in rows:
            if r["candidate"] and r["candidate"]["technology_id"] in duplicates:
                r["candidate"], r["classification_reason"] = None, "DUPLICATE_TECHNOLOGY_ID"
    return {
        "classification": CLASSIFICATION, "source_sha256": roles["source_sha256"],
        "rows": rows, "container_count": len(rows),
        "candidate_count": sum(r["candidate"] is not None for r in rows),
        "candidate_ids": sorted({r["candidate"]["technology_id"] for r in rows if r["candidate"]}),
        "reason_counts": dict(sorted(Counter(r["classification_reason"] for r in rows).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
