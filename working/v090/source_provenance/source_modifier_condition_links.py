"""Fail-closed lexical join of modifier contexts to pinned-source condition blocks.

Matching file identity and opening location is diagnostic only: neither a
compiled AST nor a lexical link proves trigger truth, scope, or activation.
"""
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_MODIFIER_CONDITION_LEXICAL_LINKS"
ANCESTRY_CLASS = "NON_AUTHORITATIVE_SOURCE_CONTEXT_ANCESTRY"
INVENTORY_CLASS = "NON_AUTHORITATIVE_SOURCE_CONDITION_BLOCK_INVENTORY"


def link_conditions(ancestry, inventory):
    for source, expected in ((ancestry, ANCESTRY_CLASS), (inventory, INVENTORY_CLASS)):
        if (source.get("classification") != expected
                or source.get("source_applicability_proven") is not False
                or source.get("factory_efficiency_execution_authorized") is not False):
            raise ValueError("requires fail-closed source diagnostics")
    digest = ancestry.get("source_sha256")
    if not isinstance(digest, str) or not digest or inventory.get("source_sha256") != digest:
        raise ValueError("source archive identity mismatch")

    lookup = {}
    for block in inventory["rows"]:
        if block.get("applicability") != "UNRESOLVED":
            raise ValueError("condition applicability must remain unresolved")
        if block.get("status") not in ("STRUCTURALLY_COMPILED", "UNSUPPORTED"):
            raise ValueError("unrecognized condition status")
        key = _key(block, "opening_brace_line", "wrapper")
        lookup.setdefault(key, []).append(block["status"])

    rows = []
    for row in ancestry["rows"]:
        if (row.get("applicability") != "UNRESOLVED"
                or row.get("conditional_evaluation") != "NOT_ATTEMPTED"
                or row.get("effect_execution") != "NOT_ATTEMPTED"):
            raise ValueError("modifier applicability or execution already claimed")
        path, filehash = _identity(row)
        links = []
        for scope in row["ancestry"]:
            if scope.get("kind") != "CONDITION_LEXICAL":
                continue
            line, wrapper = scope.get("opening_line"), scope.get("name")
            if not isinstance(line, int) or isinstance(line, bool) or line < 1 or not isinstance(wrapper, str):
                raise ValueError("invalid condition ancestry")
            matches = lookup.get((path, filehash, line, wrapper), [])
            status = ("NO_MATCH" if not matches else "AMBIGUOUS" if len(matches) != 1
                      else matches[0])
            links.append({"opening_line": line, "wrapper": wrapper,
                          "link_status": status})
        rows.append({"path": path, "file_sha256": filehash,
                     "site_indices": row["site_indices"],
                     "modifier_keys": row["modifier_keys"],
                     "condition_ancestors": links,
                     "applicability": "UNRESOLVED",
                     "conditional_evaluation": "NOT_ATTEMPTED",
                     "effect_execution": "NOT_ATTEMPTED"})
    counts = Counter(link["link_status"] for row in rows for link in row["condition_ancestors"])
    return {"classification": CLASSIFICATION, "source_sha256": digest,
            "container_count": len(rows),
            "condition_link_counts": dict(sorted(counts.items())),
            "rows": rows, "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}


def _identity(row):
    path, digest = row.get("path"), row.get("file_sha256")
    if (not isinstance(path, str) or not path or path.startswith("/")
            or ".." in path.split("/") or not isinstance(digest, str) or not digest):
        raise ValueError("invalid source member identity")
    return path, digest


def _key(row, line_field, wrapper_field):
    path, digest = _identity(row)
    line, wrapper = row.get(line_field), row.get(wrapper_field)
    if (not isinstance(line, int) or isinstance(line, bool) or line < 1
            or not isinstance(wrapper, str) or not wrapper):
        raise ValueError("invalid condition block location")
    keyword_line = row.get("line")
    if (not isinstance(keyword_line, int) or isinstance(keyword_line, bool)
            or keyword_line < 1 or keyword_line > line):
        raise ValueError("invalid condition wrapper keyword line")
    return path, digest, line, wrapper
