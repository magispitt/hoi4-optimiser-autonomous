"""A006: exact join of technology candidates to accepted pre-turn serialized technologies.

Consumes the A005 technology candidate diagnostic and the accepted pre-turn
snapshot. Statuses are identity-level only:

* COMPLETED_EXACT_ID_MATCH: the exact candidate ID is a key of the complete
  serialized ``ENG.technology.technologies`` map and its entry carries an integer
  ``level`` >= 1 (the repository's established completion marker, see
  ``binary_save_import.py``: entries with ``level`` are completed, entries without
  it are research progress records).
* NOT_COMPLETED_EXACT_ID_ABSENT: the map is PRESENT, attested
  ``OBSERVED EXACT AND COMPLETE`` with a matching count, and the exact ID is not a
  key at all.
* UNRESOLVED: malformed/missing identity, an incomplete or inconsistent snapshot
  field, or a present entry without a valid completion level (for example an
  in-progress research record). Presence without ``level`` is never read as
  "not completed".

Conditional applicability, modifier execution and value semantics are never
decided; the authoritative modifier ledger stays null.
"""
from collections import Counter
from copy import deepcopy

from source_technology_contributor_candidates import CLASSIFICATION as CANDIDATE_CLASSIFICATION

CLASSIFICATION = "NON_AUTHORITATIVE_TECHNOLOGY_SAVE_COMPLETION"
COMPLETE_CLASSIFICATION = "OBSERVED EXACT AND COMPLETE"
SOURCE_PATH = "ENG.technology.technologies"


def _valid_id(value):
    return isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)


def _complete_map(snapshot):
    if not isinstance(snapshot, dict):
        return None
    section = snapshot.get("technology")
    if not isinstance(section, dict) or section.get("classification") != COMPLETE_CLASSIFICATION:
        return None
    field = section.get("completed_technologies")
    if not isinstance(field, dict):
        return None
    techs = field.get("value")
    count = section.get("completed_count")
    if (field.get("presence") != "PRESENT" or field.get("source_path") != SOURCE_PATH
            or not isinstance(techs, dict) or type(count) is not int or count != len(techs)
            or not all(_valid_id(k) and isinstance(v, dict) for k, v in techs.items())):
        return None
    return techs


def _status(tech_id, techs):
    if not _valid_id(tech_id):
        return "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING"
    if techs is None:
        return "UNRESOLVED", "SNAPSHOT_TECHNOLOGY_MAP_INCOMPLETE"
    if tech_id not in techs:
        return "NOT_COMPLETED_EXACT_ID_ABSENT", "EXACT_ID_ABSENT_FROM_COMPLETE_MAP"
    level = techs[tech_id].get("level")
    if type(level) is int and level >= 1:
        return "COMPLETED_EXACT_ID_MATCH", "EXACT_ID_WITH_COMPLETION_LEVEL"
    return "UNRESOLVED", "PRESENT_WITHOUT_COMPLETION_LEVEL"


def build_technology_save_completion(candidates, snapshot):
    if (not isinstance(candidates, dict)
            or candidates.get("classification") != CANDIDATE_CLASSIFICATION
            or candidates.get("source_applicability_proven") is not False
            or candidates.get("factory_efficiency_execution_authorized") is not False
            or candidates.get("authoritative_modifier_ledger") is not None):
        raise ValueError("requires fail-closed technology candidate diagnostics")
    techs = _complete_map(snapshot)
    rows = []
    for row in candidates["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must remain unresolved")
        candidate = row.get("candidate")
        tech_id = candidate.get("technology_id") if isinstance(candidate, dict) else None
        status, reason = _status(tech_id, techs)
        entry = techs.get(tech_id) if techs is not None and status == "COMPLETED_EXACT_ID_MATCH" else None
        rows.append({**deepcopy(row), "completion_status": status, "completion_reason": reason,
                     "serialized_completion_date": entry.get("date") if entry else None})
    return {
        "classification": CLASSIFICATION,
        "source_sha256": candidates["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "complete_serialized_technology_map": techs is not None,
        "rows": rows,
        "completion_status_counts": dict(sorted(Counter(r["completion_status"] for r in rows).items())),
        "completed_candidate_ids": sorted(r["candidate"]["technology_id"] for r in rows
                                          if r["completion_status"] == "COMPLETED_EXACT_ID_MATCH"),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
