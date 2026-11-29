"""A008: fail-closed balance-of-power (BOP) contributor identity and ENG presence.

1. Candidates. Only an assignment container whose complete named brace ancestry
   is exactly ``<bop_id> = { side = { range = { modifier = { <factory-efficiency
   key> = ... } } } }`` in a ``common/bop/*.txt`` file identifies a BOP range
   modifier candidate. The identity is the BOP ID plus the source opening lines
   of its ``side`` and ``range`` blocks; side/range ``id`` values are not parsed
   and are therefore never claimed. Every other shape, non-factory-efficiency
   keys, unsupported files, reserved or non-identifier BOP names, and a BOP ID
   declared in more than one file stay unresolved.

2. Reconciliation against the accepted pre-turn snapshot, for ENG only. A
   candidate is ``NOT_ACTIVE_FOR_ENG_EXACT_BOP_ABSENCE`` only when
   ``dynamic_conditional_state.balance_of_power`` is attested ``ABSENT`` with a
   null value (no ENG-associated entry in the serialized global power_balance
   set). Any other shape leaves every candidate UNRESOLVED. An ABSENT balance is
   never read as a zero balance, and nothing is concluded about any other
   country, the BOP's owning country, range thresholds, trigger truth or
   modifier execution. The authoritative modifier ledger stays null.
"""
import re
from collections import Counter
from copy import deepcopy

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES
from source_technology_contributor_candidates import FACTORY_EFFICIENCY_KEYS

CLASSIFICATION = "NON_AUTHORITATIVE_BOP_PRESENCE"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
DOMAIN = "common/bop"
SCOPE_COUNTRY = "ENG"
NOT_ACTIVE = "NOT_ACTIVE_FOR_ENG_EXACT_BOP_ABSENCE"
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RESERVED = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | {"side", "range", "modifier"}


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
        candidate, reason = None, "BOP_STRUCTURE_UNRESOLVED"
        if not row["path"].endswith(".txt"):
            reason = "BOP_FILE_UNSUPPORTED"
        elif not set(keys) <= FACTORY_EFFICIENCY_KEYS:
            reason = "NON_FACTORY_EFFICIENCY_KEY_PRESENT"
        elif (len(names) == 4 and names[1:] == ["side", "range", "modifier"]
                and isinstance(names[0], str) and _IDENTIFIER.match(names[0])
                and names[0] not in _RESERVED):
            candidate = {"bop_id": names[0], "side_opening_line": brace[1]["opening_line"],
                         "range_opening_line": brace[2]["opening_line"],
                         "payload_kind": "bop_range_modifier"}
            reason = "LEXICAL_BOP_RANGE_MODIFIER_CANDIDATE"
        rows.append({
            "path": row["path"], "file_sha256": row["file_sha256"],
            "brace_path": brace, "site_indices": row["site_indices"],
            "modifier_keys": sorted(keys), "candidate": candidate,
            "classification_reason": reason, "applicability": "UNRESOLVED",
        })
    rows.sort(key=lambda r: (r["path"], tuple(b["opening_line"] for b in r["brace_path"])))
    files = {}
    for r in rows:
        if r["candidate"]:
            files.setdefault(r["candidate"]["bop_id"], set()).add(r["path"])
    for r in rows:
        if r["candidate"] and len(files[r["candidate"]["bop_id"]]) > 1:
            r["candidate"], r["classification_reason"] = None, "DUPLICATE_BOP_ID"
    return rows


def _absence(snapshot):
    dyn = snapshot.get("dynamic_conditional_state") if isinstance(snapshot, dict) else None
    if not isinstance(dyn, dict):
        return False, "SNAPSHOT_DYNAMIC_STATE_MISSING"
    bop = dyn.get("balance_of_power")
    if not isinstance(bop, dict):
        return False, "SNAPSHOT_BOP_FIELD_MISSING"
    if bop.get("presence") != "ABSENT" or bop.get("value") is not None:
        return False, "SNAPSHOT_ENG_BOP_NOT_ATTESTED_ABSENT"
    return True, "EXACT_ENG_BOP_ABSENT_FROM_SERIALIZED_POWER_BALANCE"


def build_bop_presence(roles, snapshot):
    rows = _candidate_rows(roles)
    attested, absence_reason = _absence(snapshot)
    out_rows = []
    for row in rows:
        r = deepcopy(row)
        if r["candidate"] is None:
            r["presence_status"], r["presence_reason"] = "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING"
        elif not attested:
            r["presence_status"], r["presence_reason"] = "UNRESOLVED", absence_reason
        else:
            r["presence_status"], r["presence_reason"] = NOT_ACTIVE, absence_reason
        out_rows.append(r)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles["source_sha256"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "scope_country": SCOPE_COUNTRY,
        "generalized_beyond_scope_country": False,
        "exact_eng_bop_absence_attested": attested,
        "absence_reason": absence_reason,
        "rows": out_rows,
        "container_count": len(out_rows),
        "candidate_count": sum(r["candidate"] is not None for r in out_rows),
        "candidate_bop_ids": sorted({r["candidate"]["bop_id"] for r in out_rows if r["candidate"]}),
        "reason_counts": dict(sorted(Counter(r["classification_reason"] for r in out_rows).items())),
        "presence_status_counts": dict(sorted(Counter(r["presence_status"] for r in out_rows).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
