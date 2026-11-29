"""A009: fail-closed decision contributor identities joined to serialized ENG decision status.

1. Candidates. Only an assignment container whose complete named brace ancestry
   is exactly ``<category_id> = { <decision_id> = { modifier = { <factory-
   efficiency key> = ... } } }`` in a ``common/decisions/*.txt`` file (not
   ``common/decisions/categories``) identifies a decision-owned modifier
   candidate. Every other shape (``targeted_modifier``, effect or condition
   blocks, deeper nesting), non-factory-efficiency keys, reserved or
   non-identifier names and a decision ID declared more than once stay
   unresolved.

2. Exact identity join to ``dynamic_conditional_state.decision_status`` of the
   accepted pre-turn snapshot (``ENG.decision_status``). Statuses:

   * ``SERIALIZED_EXACT_ID_MATCH``: the exact decision ID appears in at least one
     recognised serialized field (``decisions_taken`` and/or the ``decision`` of
     ``decision_to_remove``, ``decision_to_re_enable``,
     ``active_targeted_decision`` or ``random_item``); the matching field names
     are listed.
   * ``UNRESOLVED``: no identity, a malformed or missing decision_status, or an
     ID that is not found. The snapshot does not attest that decision_status is
     a complete serialization (repeated save keys may collapse), so "not found"
     is never read as "not taken" or "not active".

What a match means for the modifier is deliberately not decided: whether a
taken decision's ``modifier`` block is still running, its remaining days, its
timing, removal or effect persistence all stay unresolved. The authoritative
modifier ledger stays null.
"""
import re
from collections import Counter
from copy import deepcopy

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES
from source_technology_contributor_candidates import FACTORY_EFFICIENCY_KEYS

CLASSIFICATION = "NON_AUTHORITATIVE_DECISION_IDENTITY_JOIN"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
DOMAIN = "common/decisions"
MATCH = "SERIALIZED_EXACT_ID_MATCH"
TAKEN_FIELD = "decisions_taken"
DECISION_REF_FIELDS = ("active_targeted_decision", "decision_to_re_enable",
                       "decision_to_remove", "random_item")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RESERVED = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | {
    "modifier", "targeted_modifier", "icon", "cost", "days_remove", "days_re_enable"}


def _ident(name):
    return isinstance(name, str) and bool(_IDENTIFIER.match(name)) and name not in _RESERVED


def _candidate_rows(roles):
    if (not isinstance(roles, dict) or roles.get("classification") != ROLE_CLASSIFICATION
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    rows = []
    for row in roles["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must be unresolved")
        if row.get("source_domain") != DOMAIN:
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
        path = row["path"]
        candidate, reason = None, "DECISION_STRUCTURE_UNRESOLVED"
        if not path.endswith(".txt") or path.startswith(DOMAIN + "/categories/"):
            reason = "DECISION_FILE_UNSUPPORTED"
        elif not set(keys) <= FACTORY_EFFICIENCY_KEYS:
            reason = "NON_FACTORY_EFFICIENCY_KEY_PRESENT"
        elif len(names) == 3 and names[2] == "modifier" and _ident(names[0]) and _ident(names[1]):
            candidate = {"decision_id": names[1], "category_id": names[0],
                         "payload_kind": "decision_modifier"}
            reason = "LEXICAL_DECISION_MODIFIER_CANDIDATE"
        rows.append({
            "path": path, "file_sha256": row["file_sha256"],
            "brace_path": brace, "site_indices": row["site_indices"],
            "modifier_keys": sorted(keys), "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED",
        })
    rows.sort(key=lambda r: (r["path"], tuple(b["opening_line"] for b in r["brace_path"])))
    ids = Counter(r["candidate"]["decision_id"] for r in rows if r["candidate"])
    for r in rows:
        if r["candidate"] and ids[r["candidate"]["decision_id"]] > 1:
            r["candidate"], r["classification_reason"] = None, "DUPLICATE_DECISION_ID"
    return rows


def _decision_refs(value):
    """Return the decision IDs of one reference field, or None if malformed."""
    items = value if isinstance(value, list) else [value]
    out = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("decision"), str) or not item["decision"]:
            return None
        out.append(item["decision"])
    return out


def _serialized_index(snapshot):
    """Return ({field: set(ids)}, unparsed_fields, reason) or (None, None, reason)."""
    dyn = snapshot.get("dynamic_conditional_state") if isinstance(snapshot, dict) else None
    if not isinstance(dyn, dict):
        return None, None, "SNAPSHOT_DYNAMIC_STATE_MISSING"
    status = dyn.get("decision_status")
    if (not isinstance(status, dict) or status.get("presence") != "PRESENT"
            or status.get("source_path") != "ENG.decision_status"
            or not isinstance(status.get("value"), dict)):
        return None, None, "SNAPSHOT_DECISION_STATUS_MISSING"
    value = status["value"]
    taken = value.get(TAKEN_FIELD)
    if not isinstance(taken, list) or any(not isinstance(t, str) or not t for t in taken):
        return None, None, "SNAPSHOT_DECISIONS_TAKEN_MALFORMED"
    index = {TAKEN_FIELD: set(taken)}
    for field in DECISION_REF_FIELDS:
        if field in value:
            refs = _decision_refs(value[field])
            if refs is None:
                return None, None, "SNAPSHOT_DECISION_REFERENCE_MALFORMED"
            index[field] = set(refs)
    unparsed = sorted(k for k in value if k != TAKEN_FIELD and k not in DECISION_REF_FIELDS)
    return index, unparsed, "SERIALIZED_DECISION_STATUS_INDEXED"


def build_decision_identity(roles, snapshot):
    rows = _candidate_rows(roles)
    index, unparsed, index_reason = _serialized_index(snapshot)
    out_rows = []
    for row in rows:
        r = deepcopy(row)
        cand = r["candidate"]
        fields = []
        if cand is None:
            status, reason = "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING"
        elif index is None:
            status, reason = "UNRESOLVED", index_reason
        else:
            fields = sorted(f for f, ids in index.items() if cand["decision_id"] in ids)
            if fields:
                status, reason = MATCH, "EXACT_ID_IN_SERIALIZED_DECISION_STATUS"
            else:
                status, reason = "UNRESOLVED", "EXACT_ID_NOT_FOUND_SERIALIZATION_COMPLETENESS_UNATTESTED"
        r.update(identity_status=status, identity_reason=reason, matched_fields=fields,
                 timing_semantics="UNRESOLVED", effect_persistence="UNRESOLVED")
        out_rows.append(r)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "decision_status_indexed": index is not None,
        "decision_status_reason": index_reason,
        "decision_status_completeness_attested": False,
        "serialized_decisions_taken": sorted(index[TAKEN_FIELD]) if index else None,
        "unparsed_decision_status_fields": unparsed,
        "rows": out_rows,
        "container_count": len(out_rows),
        "candidate_count": sum(r["candidate"] is not None for r in out_rows),
        "candidate_ids": sorted(r["candidate"]["decision_id"] for r in out_rows if r["candidate"]),
        "reason_counts": dict(sorted(Counter(r["classification_reason"] for r in out_rows).items())),
        "identity_status_counts": dict(sorted(Counter(r["identity_status"] for r in out_rows).items())),
        "matched_candidate_ids": sorted(r["candidate"]["decision_id"] for r in out_rows
                                        if r["identity_status"] == MATCH),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
