"""Exact serialized idea identity join; never a modifier applicability decision."""
from collections import Counter
from copy import deepcopy

from source_idea_contributor_candidates import CLASSIFICATION as CANDIDATE_CLASSIFICATION

CLASSIFICATION = "NON_AUTHORITATIVE_IDEA_SAVE_ACTIVATION"
COMPLETE_NOTE = ("complete serialized active idea list; save does not subtype "
                 "these IDs here as law vs spirit")


def _valid_id(value):
    return isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)


def _complete_ids(snapshot):
    if not isinstance(snapshot, dict):
        return None
    section = snapshot.get("ideas_laws_national_spirits")
    if not isinstance(section, dict):
        return None
    field = section.get("active_idea_ids")
    if not isinstance(field, dict):
        return None
    ids = field.get("value")
    count = section.get("active_idea_count")
    if (field.get("presence") != "PRESENT"
            or field.get("note") != COMPLETE_NOTE
            or field.get("source_path") != "ENG.politics.ideas"
            or not isinstance(ids, list)
            or type(count) is not int or count != len(ids)
            or not all(_valid_id(i) for i in ids)
            or len(set(ids)) != len(ids)):
        return None
    return set(ids)


def build_idea_save_activation(candidates, snapshot):
    if (candidates.get("classification") != CANDIDATE_CLASSIFICATION
            or candidates.get("source_applicability_proven") is not False
            or candidates.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed idea candidate diagnostics")
    ids = _complete_ids(snapshot)
    rows = []
    for row in candidates["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must remain unresolved")
        candidate = row.get("candidate")
        idea_id = candidate.get("idea_id") if isinstance(candidate, dict) else None
        status = "UNRESOLVED"
        if _valid_id(idea_id) and ids is not None:
            status = ("ACTIVE_EXACT_ID_MATCH" if idea_id in ids
                      else "INACTIVE_EXACT_ID_ABSENT")
        rows.append({**deepcopy(row), "activation_status": status})
    return {
        "classification": CLASSIFICATION,
        "source_sha256": candidates["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "complete_serialized_active_idea_list": ids is not None,
        "rows": rows,
        "activation_status_counts": dict(sorted(Counter(r["activation_status"] for r in rows).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
