"""A022: delta report between the A012-era (v1) and the A020/A021-extended (v2) contributor coverage matrices.

Diagnostics only. Reads two ``NON_AUTHORITATIVE_CONTRIBUTOR_COVERAGE_MATRIX`` outputs built from the same
pinned source and accepted pre-turn snapshot, and reports per domain and per component (cap/gain/start) the
RESOLVED_ACTIVE / RESOLVED_INACTIVE / UNRESOLVED counts before and after, every instance whose category changed,
and every instance that remains UNRESOLVED with its reason. Nothing is re-derived from source or save state and no
status is promoted: the primary blocker stays open unless the v2 matrix itself has zero UNRESOLVED instances, and even
then applicability, trigger conditions, scope and magnitude stay UNRESOLVED.
"""
from collections import Counter

from source_contributor_coverage_matrix import ACTIVE, CLASSIFICATION, INACTIVE, UNRESOLVED

DELTA_CLASSIFICATION = "NON_AUTHORITATIVE_CONTRIBUTOR_COVERAGE_DELTA"
CATEGORIES = (ACTIVE, INACTIVE, UNRESOLVED)
BLOCKER = "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"


def _ident(i):
    return (i["family"], i["path"] or "", tuple(i["opening_lines"]), i.get("numeric_save_id"), str(i["brace_path"]))


def _check(m, name):
    if (not isinstance(m, dict) or m.get("classification") != CLASSIFICATION
            or m.get("source_applicability_proven") is not False
            or m.get("factory_efficiency_execution_authorized") is not False
            or m.get("authoritative_modifier_ledger") is not None
            or m.get("applicability_resolved") is not False
            or m.get("real_root_factory_efficiency_execution") != "FAIL_CLOSED"):
        raise ValueError("%s must be a fail-closed coverage matrix" % name)
    if any(i.get("applicability") != "UNRESOLVED" or i.get("category") not in CATEGORIES for i in m["instances"]):
        raise ValueError("%s has an applicable or uncategorised instance" % name)
    idx = {}
    for i in m["instances"]:
        k = _ident(i)
        if k in idx:
            raise ValueError("%s has duplicate instance identities" % name)
        idx[k] = i
    return idx


def _counts(instances):
    """{domain: {component: {category: n}}} with 'unclassified' for instances without a cap/gain/start component."""
    out = {}
    for i in instances:
        for comp in i["components"] or ["unclassified"]:
            cell = out.setdefault(i["source_domain"], {}).setdefault(comp, {c: 0 for c in CATEGORIES})
            cell[i["category"]] += 1
    return {d: {c: out[d][c] for c in sorted(out[d])} for d in sorted(out)}


def _totals(instances):
    c = Counter(i["category"] for i in instances)
    return {k: c.get(k, 0) for k in CATEGORIES}


def _brief(i):
    return {"source_domain": i["source_domain"], "family": i["family"], "path": i["path"],
            "brace_path": i["brace_path"], "opening_lines": i["opening_lines"], "components": i["components"],
            "diagnostic": i.get("diagnostic"), "diagnostic_status": i.get("diagnostic_status"),
            "category_reason": i["category_reason"]}


def build_delta(before, after):
    b_idx, a_idx = _check(before, "before"), _check(after, "after")
    if (before.get("source_sha256") != after.get("source_sha256")
            or before.get("snapshot_sha256") != after.get("snapshot_sha256")):
        raise ValueError("matrices were built from different source or snapshot")
    if set(b_idx) != set(a_idx):
        raise ValueError("matrices do not describe the same source instances")
    if before.get("matrix_version", "v1") != "v1" or after.get("matrix_version") != "v2":
        raise ValueError("expected a v1 (before) and a v2 (after) matrix")
    changed = []
    for k in sorted(b_idx, key=lambda k: (k[0], k[1], tuple(x or 0 for x in k[2]), k[3] or 0, k[4])):
        b, a = b_idx[k], a_idx[k]
        if b["category"] != a["category"] or b["category_reason"] != a["category_reason"]:
            row = _brief(a)
            row.update(category_before=b["category"], category_after=a["category"],
                       category_reason_before=b["category_reason"])
            changed.append(row)
    remaining = [_brief(i) for i in after["instances"] if i["category"] == UNRESOLVED]
    reasons = Counter((r["source_domain"], r["category_reason"]) for r in remaining)
    b_dom, a_dom = _counts(before["instances"]), _counts(after["instances"])
    return {
        "classification": DELTA_CLASSIFICATION,
        "delta_semantics": "presence-resolution counts only; RESOLVED_ACTIVE and RESOLVED_INACTIVE are not applicability",
        "matrix_versions": {"before": "v1", "after": "v2"},
        "source_sha256": after.get("source_sha256"),
        "snapshot_sha256": after.get("snapshot_sha256"),
        "instance_count": len(a_idx),
        "totals": {"before": _totals(before["instances"]), "after": _totals(after["instances"])},
        "by_domain_component": {d: {"before": b_dom.get(d, {}), "after": a_dom.get(d, {})}
                                for d in sorted(set(b_dom) | set(a_dom))},
        "changed_instance_count": len(changed),
        "changed_instances": changed,
        "remaining_unresolved_count": len(remaining),
        "remaining_unresolved_reason_counts": [
            {"source_domain": d, "category_reason": r, "count": n} for (d, r), n in sorted(reasons.items())],
        "remaining_unresolved": remaining,
        "primary_blocker": BLOCKER,
        "primary_blocker_status": "OPEN" if remaining else "OPEN_APPLICABILITY_UNRESOLVED",
        "applicability_resolved": False,
        "real_root_factory_efficiency_execution": "FAIL_CLOSED",
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def render_markdown(delta):
    t = delta["totals"]
    L = ["# Contributor coverage matrix v2 delta (A022, non-authoritative diagnostics)", "",
         "Classification: `%s`. Presence resolution only: `RESOLVED_ACTIVE` / `RESOLVED_INACTIVE` are not "
         "applicability, trigger-condition, scope or magnitude proof." % delta["classification"], "",
         "Primary blocker `%s`: **%s**. Real-root factory-efficiency execution stays `FAIL_CLOSED`; no ledger, "
         "no status promoted." % (delta["primary_blocker"], delta["primary_blocker_status"]), "",
         "Source sha256 `%s`; snapshot sha256 `%s`; %d instances." % (
             delta["source_sha256"], delta["snapshot_sha256"], delta["instance_count"]), "",
         "## Totals", "", "| | RESOLVED_ACTIVE | RESOLVED_INACTIVE | UNRESOLVED |", "|---|---:|---:|---:|"]
    for k in ("before", "after"):
        L.append("| %s (%s) | %d | %d | %d |" % (k, delta["matrix_versions"][k], t[k][ACTIVE], t[k][INACTIVE],
                                                t[k][UNRESOLVED]))
    L += ["", "## By domain and component (before -> after; ACTIVE / INACTIVE / UNRESOLVED)", "",
          "| Domain | Component | Before | After |", "|---|---|---|---|"]
    f = lambda c: "-" if not c else "%d / %d / %d" % (c[ACTIVE], c[INACTIVE], c[UNRESOLVED])
    for d, v in delta["by_domain_component"].items():
        for comp in sorted(set(v["before"]) | set(v["after"])):
            L.append("| `%s` | %s | %s | %s |" % (d, comp, f(v["before"].get(comp)), f(v["after"].get(comp))))
    L += ["", "## Instances whose category or category reason changed (%d)" % delta["changed_instance_count"], ""]
    for r in delta["changed_instances"]:
        L.append("- `%s` %s lines %s: %s -> %s (`%s`; was `%s`)" % (
            r["source_domain"], r["brace_path"], r["opening_lines"], r["category_before"], r["category_after"],
            r["category_reason"], r["category_reason_before"]))
    L += ["", "## Remaining UNRESOLVED by reason (%d)" % delta["remaining_unresolved_count"], "",
          "| Domain | Reason | Count |", "|---|---|---:|"]
    for r in delta["remaining_unresolved_reason_counts"]:
        L.append("| `%s` | `%s` | %d |" % (r["source_domain"], r["category_reason"], r["count"]))
    L += ["", "The full list of remaining UNRESOLVED instances, each with its reason, is in the JSON report "
          "(`remaining_unresolved`).", ""]
    return "\n".join(L)
