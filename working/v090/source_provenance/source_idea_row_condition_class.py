"""A004: structural condition/scope class of active-idea factory-efficiency rows.

Consumes the A003 active-idea row diagnostic, the source-location inventory it
was built from, and the pinned-source literal condition-block inventory.

A row is promoted to UNCONDITIONAL only when source structure positively proves,
under the supported lexical parser, that no condition or scope wrapper can gate
the assignment:

* the assignment sits directly inside ``ideas = { <category> = { <idea_id> = {
  modifier = { ... } } } }`` with exactly that four-block ancestry, the idea ID
  equal to the row's exact active identity, and payload ``modifier`` (a
  ``targeted_modifier`` names a target scope and stays unresolved);
* no ancestor block name is a condition, effect or iteration wrapper;
* the condition-block inventory scanned the same pinned source without skipping
  any oversized file, and it records **no** condition block of any wrapper or
  status anywhere in that exact file (path + SHA-256). Because the inventory has
  no block extents, a condition block anywhere in the file keeps the row
  unresolved rather than guessing whether it lies inside the idea.

The absence of a CONDITION_LEXICAL link in the lexical join is never treated as
absence of a condition. Everything not positively proven stays
CONDITION_OR_SCOPE_UNRESOLVED. UNCONDITIONAL is a structural statement about
source text only: it never proves modifier execution, value semantics or an
authoritative modifier ledger.
"""
from collections import Counter

from source_container_context_ancestry import CONDITION_NAMES, EFFECT_NAMES, ITERATION_NAMES
from source_condition_compiler import WRAPPERS
from source_condition_block_inventory import CLASSIFICATION as CONDITION_INVENTORY_CLASSIFICATION
from source_idea_factory_efficiency_rows import (
    CLASSIFICATION as ROWS_CLASSIFICATION, FACTORY_EFFICIENCY_KEYS, INVENTORY_CLASSIFICATION)

CLASSIFICATION = "NON_AUTHORITATIVE_ACTIVE_IDEA_ROW_CONDITION_CLASS"
UNCONDITIONAL = "UNCONDITIONAL"
UNRESOLVED = "CONDITION_OR_SCOPE_UNRESOLVED"
_GATING_NAMES = CONDITION_NAMES | EFFECT_NAMES | ITERATION_NAMES | WRAPPERS


def _require_fail_closed(doc, classification, what):
    if (not isinstance(doc, dict) or doc.get("classification") != classification
            or doc.get("source_applicability_proven") is not False
            or doc.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError(f"requires fail-closed {what}")


def _files_with_conditions(condition_inventory):
    files = set()
    for block in condition_inventory["rows"]:
        if block.get("applicability") != "UNRESOLVED":
            raise ValueError("condition applicability must remain unresolved")
        path, digest = block.get("path"), block.get("file_sha256")
        if not isinstance(path, str) or not path or not isinstance(digest, str) or not digest:
            raise ValueError("invalid condition block identity")
        files.add((path, digest))
    return files


def _reason(row, site, conditioned_files, inventory_complete):
    if site["path"] != row["path"] or site["file_sha256"] != row["file_sha256"] \
            or site["line"] != row["line"] or site["key"] != row["key"]:
        raise ValueError("row does not match its inventory site")
    if row.get("activation_status") != "ACTIVE_EXACT_ID_MATCH":
        raise ValueError("only exact active idea rows can be classified")
    if row.get("condition_scope_applicability") != "UNRESOLVED":
        raise ValueError("input row already claims condition/scope applicability")
    if row["key"] not in FACTORY_EFFICIENCY_KEYS:
        raise ValueError("row is not a factory-efficiency assignment")
    if site.get("syntax_status") == "MALFORMED_SOURCE":
        return "MALFORMED_SOURCE"
    names = [b.get("name") for b in site["enclosing_blocks"]]
    if row.get("payload_kind") != "modifier" or names[-1:] != ["modifier"]:
        return "PAYLOAD_NOT_PLAIN_MODIFIER"
    if (len(names) != 4 or names[0] != "ideas" or names[1] != row.get("idea_category")
            or names[2] != row.get("idea_id")):
        return "ANCESTRY_NOT_EXACT_IDEA_MODIFIER"
    if any(not isinstance(n, str) or not n or n in _GATING_NAMES for n in names):
        return "GATING_OR_UNNAMED_ANCESTOR"
    if not inventory_complete:
        return "CONDITION_INVENTORY_INCOMPLETE"
    if not row["path"].lower().endswith(".txt"):
        return "FILE_NOT_SCANNED_FOR_CONDITIONS"
    if (row["path"], row["file_sha256"]) in conditioned_files:
        return "CONDITION_BLOCK_IN_SAME_FILE"
    return None


def classify_active_idea_row_conditions(rows_doc, inventory, condition_inventory):
    _require_fail_closed(rows_doc, ROWS_CLASSIFICATION, "active-idea factory-efficiency rows")
    if rows_doc.get("authoritative_modifier_ledger") is not None:
        raise ValueError("row diagnostics must not carry a modifier ledger")
    _require_fail_closed(inventory, INVENTORY_CLASSIFICATION, "source-location inventory")
    _require_fail_closed(condition_inventory, CONDITION_INVENTORY_CLASSIFICATION,
                         "condition-block inventory")
    digest = rows_doc.get("source_sha256")
    if (not isinstance(digest, str) or not digest or inventory.get("source_sha256") != digest
            or condition_inventory.get("source_sha256") != digest):
        raise ValueError("inputs derive from different pinned sources")
    skipped = condition_inventory.get("oversized_files_skipped")
    inventory_complete = type(skipped) is int and skipped == 0
    conditioned_files = _files_with_conditions(condition_inventory)
    sites = inventory["sites"]
    rows = []
    for row in rows_doc["rows"]:
        index = row.get("inventory_site_index")
        if type(index) is not int or not 0 <= index < len(sites):
            raise ValueError("site index outside inventory")
        reason = _reason(row, sites[index], conditioned_files, inventory_complete)
        rows.append({**row,
                     "condition_scope_class": UNCONDITIONAL if reason is None else UNRESOLVED,
                     "condition_scope_reason": ("STRUCTURALLY_PROVEN_NO_CONDITION_WRAPPER"
                                                if reason is None else reason),
                     "condition_scope_applicability": "UNRESOLVED" if reason else UNCONDITIONAL})
    rows.sort(key=lambda r: (r["idea_id"], r["path"], r["line"], r["column"], r["key"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": digest,
        "snapshot_sha256": rows_doc.get("snapshot_sha256"),
        "condition_inventory_complete": inventory_complete,
        "rows": rows,
        "row_count": len(rows),
        "class_counts": dict(sorted(Counter(r["condition_scope_class"] for r in rows).items())),
        "reason_counts": dict(sorted(Counter(r["condition_scope_reason"] for r in rows).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
