"""A010: fail-closed leader/adviser contributor identities joined to accepted ENG save characters.

1. Candidates. Only an assignment container whose complete named brace
   ancestry is exactly ``leader_traits = { <trait_id> = { ... } }`` in a
   ``common/country_leader/*.txt`` file, carrying only factory-efficiency keys,
   identifies a trait-owned modifier candidate. Other shapes, non-factory-
   efficiency keys, reserved or non-identifier names, and a trait ID declared
   more than once stay unresolved. Containers in ``common/characters`` (inline
   character modifiers) are listed but never become candidates.

2. Save-side character instances, from the accepted pre-turn snapshot's
   ``leaders_advisers_traits`` section only:

   * appointed advisors (``ENG.characters.appointed_advisors``) are joined by
     exact numeric character ID to ``referenced_character_records`` and then to
     exactly one advisor role whose ``slot`` equals the appointed slot; that
     role's idea token and traits are the advisor's serialized identity. A
     missing record, or zero or several matching roles, stays UNRESOLVED.
   * ruling-party country-leader references
     (``ENG.politics.parties.<ruling>.country_leader``) are joined by exact
     numeric ID to their records' ``country_leader_traits``. The snapshot marks
     the active-country-leader pointer ``PRESENT_SEMANTICS_UNRESOLVED``, so no
     reference (including the first) is assumed to be the active leader.

3. Identity status per candidate trait row:

   * ``APPOINTED_ADVISOR_TRAIT_MATCH``: the exact trait ID is a serialized trait
     of a resolved appointed advisor role (character IDs, slots, idea tokens
     listed).
   * ``RULING_PARTY_LEADER_REF_TRAIT_MATCH_ACTIVE_POINTER_UNRESOLVED``: the exact
     trait ID is a serialized country-leader trait of a ruling-party leader
     reference, and of no resolved appointed advisor.
   * ``UNRESOLVED``: no identity, malformed/missing character state, or an ID
     not found. The character section is classified as partial and trait
     serialization completeness is not attested, so "not found" is never read
     as "not held".

Whether a matched trait's modifier actually applies (trait-local conditions,
ideology gating, the active-leader pointer) is not decided: ``activation`` and
``applicability`` stay UNRESOLVED and the authoritative modifier ledger stays
null.
"""
import re
from collections import Counter
from copy import deepcopy

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES
from source_technology_contributor_candidates import FACTORY_EFFICIENCY_KEYS

CLASSIFICATION = "NON_AUTHORITATIVE_LEADER_ADVISER_IDENTITY_JOIN"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
TRAIT_DOMAIN = "common/country_leader"
CHARACTER_DOMAIN = "common/characters"
ADVISOR_MATCH = "APPOINTED_ADVISOR_TRAIT_MATCH"
LEADER_MATCH = "RULING_PARTY_LEADER_REF_TRAIT_MATCH_ACTIVE_POINTER_UNRESOLVED"
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RESERVED = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | {
    "leader_traits", "modifier", "targeted_modifier", "random", "sprite", "ai_will_do"}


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
        domain = row.get("source_domain")
        if domain not in (TRAIT_DOMAIN, CHARACTER_DOMAIN):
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
        candidate, reason = None, "TRAIT_STRUCTURE_UNRESOLVED"
        if domain == CHARACTER_DOMAIN:
            reason = "CHARACTER_INLINE_MODIFIER_UNSUPPORTED"
        elif not path.endswith(".txt"):
            reason = "TRAIT_FILE_UNSUPPORTED"
        elif not set(keys) <= FACTORY_EFFICIENCY_KEYS:
            reason = "NON_FACTORY_EFFICIENCY_KEY_PRESENT"
        elif len(names) == 2 and names[0] == "leader_traits" and _ident(names[1]):
            candidate = {"trait_id": names[1], "payload_kind": "trait_inline_modifier"}
            reason = "LEXICAL_TRAIT_MODIFIER_CANDIDATE"
        rows.append({
            "path": path, "source_domain": domain, "file_sha256": row["file_sha256"],
            "brace_path": brace, "site_indices": row["site_indices"],
            "modifier_keys": sorted(keys), "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED",
        })
    rows.sort(key=lambda r: (r["path"], tuple(b["opening_line"] for b in r["brace_path"])))
    ids = Counter(r["candidate"]["trait_id"] for r in rows if r["candidate"])
    for r in rows:
        if r["candidate"] and ids[r["candidate"]["trait_id"]] > 1:
            r["candidate"], r["classification_reason"] = None, "DUPLICATE_TRAIT_ID"
    return rows


def _char_id(ref):
    ch = ref.get("character") if isinstance(ref, dict) else None
    cid = ch.get("id") if isinstance(ch, dict) else None
    return cid if type(cid) is int else None


def _str_list(value):
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def _character_state(snapshot):
    """Return (state, reason); state is None when the section is unusable."""
    sec = snapshot.get("leaders_advisers_traits") if isinstance(snapshot, dict) else None
    if not isinstance(sec, dict):
        return None, "SNAPSHOT_CHARACTER_SECTION_MISSING"
    recs = sec.get("referenced_character_records")
    adv = sec.get("appointed_advisors")
    lead = sec.get("serialized_ruling_party_leader_refs")
    for field, path in ((recs, None), (adv, "ENG.characters.appointed_advisors")):
        if not isinstance(field, dict) or field.get("presence") != "PRESENT" or not isinstance(
                field.get("value"), list) or (path and field.get("source_path") != path):
            return None, "SNAPSHOT_CHARACTER_STATE_MISSING"
    if (not isinstance(lead, dict) or lead.get("presence") != "PRESENT"
            or not isinstance(lead.get("value"), list)
            or not str(lead.get("source_path", "")).startswith("ENG.politics.parties.")):
        return None, "SNAPSHOT_RULING_PARTY_LEADER_REFS_MISSING"
    records = {}
    for rec in recs["value"]:
        cid = rec.get("numeric_character_id") if isinstance(rec, dict) else None
        if type(cid) is not int or cid in records or rec.get("country") != "ENG":
            return None, "SNAPSHOT_CHARACTER_RECORD_MALFORMED"
        roles = rec.get("advisor_roles")
        if not _str_list(rec.get("country_leader_traits")) and rec.get("country_leader_traits") != []:
            return None, "SNAPSHOT_CHARACTER_RECORD_MALFORMED"
        if not isinstance(roles, list) or any(
                not isinstance(r, dict) or not isinstance(r.get("slot"), str)
                or not (_str_list(r.get("traits")) or r.get("traits") == []) for r in roles):
            return None, "SNAPSHOT_CHARACTER_RECORD_MALFORMED"
        records[cid] = rec
    instances = []
    for a in adv["value"]:
        cid, slot = _char_id(a), a.get("slot") if isinstance(a, dict) else None
        if cid is None or not isinstance(slot, str):
            return None, "SNAPSHOT_APPOINTED_ADVISOR_MALFORMED"
        inst = {"role": "appointed_advisor", "numeric_character_id": cid, "slot": slot,
                "token": None, "idea_token": None, "traits": [], "identity_status": "UNRESOLVED"}
        rec = records.get(cid)
        if rec is None:
            inst["identity_reason"] = "CHARACTER_RECORD_NOT_REFERENCED"
        else:
            inst["token"] = rec.get("token")
            match = [r for r in rec["advisor_roles"] if r["slot"] == slot]
            if len(match) != 1:
                inst["identity_reason"] = "ADVISOR_ROLE_SLOT_MATCH_NOT_UNIQUE"
            else:
                inst.update(idea_token=match[0].get("idea_token"), traits=sorted(match[0]["traits"]),
                            identity_status="RESOLVED", identity_reason="EXACT_ID_AND_SLOT")
        instances.append(inst)
    for pos, ref in enumerate(lead["value"]):
        cid = _char_id(ref)
        if cid is None:
            return None, "SNAPSHOT_RULING_PARTY_LEADER_REF_MALFORMED"
        rec = records.get(cid)
        inst = {"role": "ruling_party_leader_ref", "numeric_character_id": cid,
                "serialized_position": pos, "ideology": ref.get("ideology"),
                "token": rec.get("token") if rec else None,
                "traits": sorted(rec["country_leader_traits"]) if rec else [],
                "identity_status": "RESOLVED" if rec else "UNRESOLVED",
                "identity_reason": "EXACT_ID" if rec else "CHARACTER_RECORD_NOT_REFERENCED",
                "active_leader": "UNRESOLVED"}
        instances.append(inst)
    return instances, "CHARACTER_STATE_INDEXED"


def build_leader_adviser_identity(roles, snapshot):
    rows = _candidate_rows(roles)
    instances, state_reason = _character_state(snapshot)
    resolved = [i for i in (instances or []) if i["identity_status"] == "RESOLVED"]
    out_rows = []
    for row in rows:
        r = deepcopy(row)
        cand, holders = r["candidate"], []
        if cand is None:
            status, reason = "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING"
        elif instances is None:
            status, reason = "UNRESOLVED", state_reason
        else:
            holders = [{k: i.get(k) for k in ("role", "numeric_character_id", "slot", "idea_token",
                                              "serialized_position")}
                       for i in resolved if cand["trait_id"] in i["traits"]]
            roles_hit = {h["role"] for h in holders}
            if "appointed_advisor" in roles_hit:
                status, reason = ADVISOR_MATCH, "EXACT_TRAIT_ID_ON_APPOINTED_ADVISOR_ROLE"
            elif roles_hit:
                status, reason = LEADER_MATCH, "EXACT_TRAIT_ID_ON_RULING_PARTY_LEADER_REF"
            else:
                status, reason = "UNRESOLVED", "EXACT_ID_NOT_FOUND_TRAIT_SERIALIZATION_COMPLETENESS_UNATTESTED"
        r.update(identity_status=status, identity_reason=reason, holders=holders,
                 activation="UNRESOLVED")
        out_rows.append(r)
    candidate_ids = {r["candidate"]["trait_id"] for r in out_rows if r["candidate"]}
    referenced = sorted({t for i in resolved for t in i["traits"]})
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "character_state_indexed": instances is not None,
        "character_state_reason": state_reason,
        "trait_serialization_completeness_attested": False,
        "active_country_leader_pointer": "UNRESOLVED",
        "character_instances": instances,
        "instance_status_counts": dict(sorted(Counter(
            i["identity_status"] for i in (instances or [])).items())),
        "referenced_trait_ids": referenced,
        "referenced_trait_ids_without_lexical_candidate": sorted(set(referenced) - candidate_ids),
        "rows": out_rows,
        "container_count": len(out_rows),
        "candidate_count": sum(r["candidate"] is not None for r in out_rows),
        "candidate_ids": sorted(candidate_ids),
        "reason_counts": dict(sorted(Counter(r["classification_reason"] for r in out_rows).items())),
        "identity_status_counts": dict(sorted(Counter(r["identity_status"] for r in out_rows).items())),
        "matched_candidate_ids": sorted(r["candidate"]["trait_id"] for r in out_rows
                                        if r["identity_status"] in (ADVISOR_MATCH, LEADER_MATCH)),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
