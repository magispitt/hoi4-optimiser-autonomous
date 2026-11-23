"""Fail-closed source-defined idea identity candidates, not active contributors.

Only an unambiguous named `ideas = { category = { idea_id = {
modifier = { ... } } } }` ancestor can identify a candidate idea.
No country ownership, trigger truth, DLC, duration, or activation is inferred.
"""
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_IDEA_CONTRIBUTOR_CANDIDATES"

def build_idea_candidates(roles):
    if (roles.get("classification") != "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    rows = []
    for row in roles["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must be unresolved")
        names = [s.get("name") for s in row["brace_path"]]
        lines = [s.get("opening_line") for s in row["brace_path"]]
        if any(not isinstance(line, int) or line < 1 for line in lines):
            raise ValueError("invalid brace ancestry")
        candidate = None
        reason = "UNSUPPORTED_SOURCE_STRUCTURE"
        if row["source_domain"] == "common/ideas":
            if (len(names) == 4 and names[0] == "ideas"
                    and all(isinstance(n, str) and n for n in names[1:])
                    and names[-1] in ("modifier", "targeted_modifier")
                    and row["structural_role_hint"] == "MODIFIER_PAYLOAD_CANDIDATE"):
                candidate = {"category": names[1], "idea_id": names[2],
                             "payload_kind": names[3]}
                reason = "LEXICAL_IDEA_DECLARATION_CANDIDATE"
            else:
                reason = "IDEA_STRUCTURE_UNRESOLVED"
        rows.append({
            "path": row["path"], "file_sha256": row["file_sha256"],
            "brace_path": row["brace_path"], "site_indices": row["site_indices"],
            "modifier_keys": row["modifier_keys"], "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED"
        })
    counts = dict(sorted(Counter(r["classification_reason"] for r in rows).items()))
    return {"classification": CLASSIFICATION, "source_sha256": roles["source_sha256"],
            "rows": rows, "candidate_count": sum(r["candidate"] is not None for r in rows),
            "reason_counts": counts, "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}
