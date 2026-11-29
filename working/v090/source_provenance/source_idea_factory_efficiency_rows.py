"""Factory-efficiency assignment rows of exactly-active ideas; never a modifier ledger.

Consumes the idea save-activation diagnostic (A001/A002) and the source-location
inventory it was derived from. Only rows whose idea ID is an exact member of the
complete serialized active idea list (ACTIVE_EXACT_ID_MATCH) contribute rows.
Each row keeps the exact source path/file hash/line/column/key provenance. A
scalar literal is carried only as a candidate value; any other syntax stays
UNRESOLVED. Condition/scope applicability is never decided here.
"""
from collections import Counter

from source_idea_save_activation import CLASSIFICATION as ACTIVATION_CLASSIFICATION, _complete_ids

CLASSIFICATION = "NON_AUTHORITATIVE_ACTIVE_IDEA_FACTORY_EFFICIENCY_ROWS"
INVENTORY_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY"
FACTORY_EFFICIENCY_KEYS = (
    "production_factory_max_efficiency_factor",
    "production_factory_efficiency_gain_factor",
    "production_factory_start_efficiency_factor",
)


def _require_fail_closed(doc, classification, what):
    if (not isinstance(doc, dict) or doc.get("classification") != classification
            or doc.get("source_applicability_proven") is not False
            or doc.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError(f"requires fail-closed {what}")


def build_active_idea_factory_efficiency_rows(activation, inventory, snapshot=None):
    _require_fail_closed(activation, ACTIVATION_CLASSIFICATION, "idea save-activation diagnostics")
    if activation.get("authoritative_modifier_ledger") is not None:
        raise ValueError("activation diagnostics must not carry a modifier ledger")
    _require_fail_closed(inventory, INVENTORY_CLASSIFICATION, "source-location inventory")
    if activation.get("source_sha256") != inventory.get("source_sha256"):
        raise ValueError("activation and inventory derive from different pinned sources")
    sites = inventory["sites"]
    rows = []
    active_containers = 0
    for container in activation["rows"]:
        if container.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must remain unresolved")
        if container.get("activation_status") != "ACTIVE_EXACT_ID_MATCH":
            continue
        candidate = container.get("candidate")
        if not isinstance(candidate, dict) or not isinstance(candidate.get("idea_id"), str):
            raise ValueError("active row lacks an exact idea identity")
        active_containers += 1
        brace = [(b.get("name"), b.get("opening_line")) for b in container["brace_path"]]
        for index in container["site_indices"]:
            if type(index) is not int or not 0 <= index < len(sites):
                raise ValueError("site index outside inventory")
            site = sites[index]
            site_brace = [(b.get("name"), b.get("opening_line")) for b in site["enclosing_blocks"]]
            if (site["path"] != container["path"] or site["file_sha256"] != container["file_sha256"]
                    or site_brace != brace or site["key"] not in container["modifier_keys"]):
                raise ValueError("inventory site does not belong to the active idea container")
            if site["key"] not in FACTORY_EFFICIENCY_KEYS:
                raise ValueError("inventory site is not a factory-efficiency assignment")
            scalar = site["syntax_status"] == "SCALAR_LITERAL_CANDIDATE"
            rows.append({
                "idea_id": candidate["idea_id"], "idea_category": candidate.get("category"),
                "payload_kind": candidate.get("payload_kind"),
                "activation_status": "ACTIVE_EXACT_ID_MATCH",
                "path": site["path"], "file_sha256": site["file_sha256"],
                "line": site["line"], "column": site["column"], "key": site["key"],
                "inventory_site_index": index, "syntax_status": site["syntax_status"],
                "value_status": "SCALAR_LITERAL_CANDIDATE" if scalar else "UNRESOLVED",
                "value_candidate": site["scalar_literal_candidate"] if scalar else None,
                "condition_scope_applicability": "UNRESOLVED",
            })
    rows.sort(key=lambda r: (r["idea_id"], r["path"], r["line"], r["column"], r["key"]))
    # Diagnostic only: unresolved source structures whose brace names exactly equal an
    # active ID. Such containers are NOT joined; they show what this join cannot see.
    ids = _complete_ids(snapshot) if snapshot is not None else None
    unresolved_naming_active = None
    if ids is not None:
        unresolved_naming_active = sum(
            1 for c in activation["rows"] if c.get("activation_status") == "UNRESOLVED"
            and any(b.get("name") in ids for b in c["brace_path"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": inventory["source_sha256"],
        "snapshot_sha256": activation.get("snapshot_sha256"),
        "complete_serialized_active_idea_list": activation.get("complete_serialized_active_idea_list") is True,
        "active_idea_container_count": active_containers,
        "rows": rows,
        "row_count": len(rows),
        "value_status_counts": dict(sorted(Counter(r["value_status"] for r in rows).items())),
        "activation_status_counts": dict(activation.get("activation_status_counts", {})),
        "unresolved_containers_naming_active_id": unresolved_naming_active,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
