"""A007: fail-closed dynamic-modifier contributor identity and serialized presence.

Two stages, both identity-level only:

1. Candidates. Only an assignment container whose complete named brace ancestry
   is exactly ``<dynamic_modifier_id> = { <factory-efficiency key> = ... }`` in a
   ``common/dynamic_modifiers/*.txt`` file identifies a dynamic-modifier
   candidate. Deeper nesting (``remove_trigger``, ``enable``, any condition or
   effect block), non-factory-efficiency keys, unsupported files, reserved or
   non-identifier names and duplicate IDs stay unresolved.

2. Reconciliation against the accepted pre-turn snapshot. A candidate is
   ``NOT_APPLIED_EXACT_COUNTRY_AND_STATE_ABSENCE`` only when both

   * ``country_dynamic_modifier`` is attested ``ABSENT`` for the complete ``ENG``
     country block (``value`` null), and
   * ``state_dynamic_modifiers`` is ``PRESENT`` with an exactly empty list, over a
     non-empty, PRESENT list of ENG owned/controlled state IDs.

   Any other snapshot shape (missing, malformed, or a non-empty serialized
   dynamic-modifier set this module does not parse) leaves every candidate
   UNRESOLVED. This is a statement about serialized save presence only; it never
   decides trigger truth, variable values, scope or modifier execution.

``active_targeted_modifier`` is a separate mechanism. Its serialized entries are
reported (count and state IDs) with status UNRESOLVED and never change any
dynamic-modifier candidate status. The authoritative modifier ledger stays null.
"""
import re
from collections import Counter
from copy import deepcopy

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES
from source_technology_contributor_candidates import FACTORY_EFFICIENCY_KEYS

CLASSIFICATION = "NON_AUTHORITATIVE_DYNAMIC_MODIFIER_PRESENCE"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
DOMAIN = "common/dynamic_modifiers"
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RESERVED = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | {
    "modifier", "enable", "remove_trigger", "icon", "attacker_modifier"}

NOT_APPLIED = "NOT_APPLIED_EXACT_COUNTRY_AND_STATE_ABSENCE"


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
        candidate, reason = None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"
        if not row["path"].endswith(".txt"):
            reason = "DYNAMIC_MODIFIER_FILE_UNSUPPORTED"
        elif row.get("structural_role_hint") in ("UNRESOLVED_SCOPE", "UNRESOLVED_TOP_LEVEL"):
            reason = "DYNAMIC_MODIFIER_SCOPE_UNRESOLVED"
        elif not set(keys) <= FACTORY_EFFICIENCY_KEYS:
            reason = "NON_FACTORY_EFFICIENCY_KEY_PRESENT"
        elif (len(names) == 1 and isinstance(names[0], str) and _IDENTIFIER.match(names[0])
                and names[0] not in _RESERVED):
            candidate = {"dynamic_modifier_id": names[0], "payload_kind": "dynamic_modifier_body"}
            reason = "LEXICAL_DYNAMIC_MODIFIER_DECLARATION_CANDIDATE"
        rows.append({
            "path": row["path"], "file_sha256": row["file_sha256"],
            "brace_path": brace, "site_indices": row["site_indices"],
            "modifier_keys": sorted(keys), "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED",
        })
    rows.sort(key=lambda r: (r["path"], tuple(b["opening_line"] for b in r["brace_path"])))
    ids = Counter(r["candidate"]["dynamic_modifier_id"] for r in rows if r["candidate"])
    for r in rows:
        if r["candidate"] and ids[r["candidate"]["dynamic_modifier_id"]] > 1:
            r["candidate"], r["classification_reason"] = None, "DUPLICATE_DYNAMIC_MODIFIER_ID"
    return rows


def _absence(snapshot):
    """Return (attested, reason, eng_state_ids)."""
    dyn = snapshot.get("dynamic_conditional_state") if isinstance(snapshot, dict) else None
    if not isinstance(dyn, dict):
        return False, "SNAPSHOT_DYNAMIC_STATE_MISSING", None
    country = dyn.get("country_dynamic_modifier")
    if not isinstance(country, dict):
        return False, "SNAPSHOT_COUNTRY_DYNAMIC_MODIFIER_MISSING", None
    if country.get("presence") != "ABSENT" or country.get("value") is not None:
        return False, "SNAPSHOT_COUNTRY_DYNAMIC_MODIFIER_NOT_ATTESTED_ABSENT", None
    if country.get("source_path") != "ENG":
        return False, "SNAPSHOT_COUNTRY_DYNAMIC_MODIFIER_SCOPE_MISMATCH", None
    state = dyn.get("state_dynamic_modifiers")
    if not isinstance(state, dict) or state.get("presence") != "PRESENT":
        return False, "SNAPSHOT_STATE_DYNAMIC_MODIFIERS_MISSING", None
    if not isinstance(state.get("value"), list):
        return False, "SNAPSHOT_STATE_DYNAMIC_MODIFIERS_MALFORMED", None
    if state["value"] != []:
        return False, "SNAPSHOT_STATE_DYNAMIC_MODIFIERS_PRESENT_UNMAPPED", None
    owned = dyn.get("eng_owned_or_controlled_state_ids")
    ids = owned.get("value") if isinstance(owned, dict) else None
    if (not isinstance(owned, dict) or owned.get("presence") != "PRESENT"
            or not isinstance(ids, list) or not ids
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        return False, "SNAPSHOT_ENG_STATE_COVERAGE_UNRESOLVED", None
    return True, "EXACT_COUNTRY_ABSENT_AND_EMPTY_STATE_DYNAMIC_MODIFIERS", sorted(ids)


def _targeted(snapshot):
    dyn = snapshot.get("dynamic_conditional_state") if isinstance(snapshot, dict) else None
    section = dyn.get("state_active_targeted_modifiers") if isinstance(dyn, dict) else None
    out = {"mechanism": "active_targeted_modifier", "status": "UNRESOLVED",
           "serialized_entry_count": None, "serialized_state_ids": None,
           "affects_dynamic_modifier_status": False}
    value = section.get("value") if isinstance(section, dict) else None
    if (not isinstance(section, dict) or section.get("presence") != "PRESENT_SEMANTICS_UNRESOLVED"
            or not isinstance(value, list)
            or any(not isinstance(e, dict) or type(e.get("state_id")) is not int for e in value)):
        out["reason"] = "SNAPSHOT_TARGETED_MODIFIER_FIELD_UNRESOLVED"
        return out
    out.update(serialized_entry_count=len(value),
               serialized_state_ids=sorted(e["state_id"] for e in value),
               reason="SEPARATE_MECHANISM_SEMANTICS_UNRESOLVED")
    return out


def build_dynamic_modifier_presence(roles, snapshot):
    rows = _candidate_rows(roles)
    attested, absence_reason, state_ids = _absence(snapshot)
    out_rows = []
    for row in rows:
        r = deepcopy(row)
        cand = r["candidate"]
        if cand is None:
            r["presence_status"], r["presence_reason"] = "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING"
        elif not attested:
            r["presence_status"], r["presence_reason"] = "UNRESOLVED", absence_reason
        else:
            r["presence_status"], r["presence_reason"] = NOT_APPLIED, absence_reason
        out_rows.append(r)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "exact_country_and_state_absence_attested": attested,
        "absence_reason": absence_reason,
        "eng_state_ids_covered": state_ids,
        "rows": out_rows,
        "container_count": len(out_rows),
        "candidate_count": sum(r["candidate"] is not None for r in out_rows),
        "candidate_ids": sorted(r["candidate"]["dynamic_modifier_id"] for r in out_rows if r["candidate"]),
        "reason_counts": dict(sorted(Counter(r["classification_reason"] for r in out_rows).items())),
        "presence_status_counts": dict(sorted(Counter(r["presence_status"] for r in out_rows).items())),
        "active_targeted_modifier": _targeted(snapshot),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
