"""A012: fail-closed contributor-resolution coverage matrix for factory-efficiency cap/gain/start.

Combines the independently built, non-authoritative contributor diagnostics into
one machine-readable matrix. Nothing is re-derived here: every instance's
category comes from a fixed whitelist over the owning diagnostic's own status.

Instances:

* every pinned-source factory-efficiency container of the source role
  diagnostics (``production_factory_{max_efficiency,efficiency_gain,
  start_efficiency}_factor``), owned by exactly one diagnostic per source
  domain (ideas, technologies, dynamic modifiers, balance of power, decisions,
  country-leader traits, national focuses, static modifiers). Domains without a diagnostic, and owned containers missing
  from their diagnostic, are UNRESOLVED;
* every ENG MIO instance of the MIO identity join (line-scoped
  ``production_efficiency_{cap,gain}_factor``).

Categories (``RESOLVED_ACTIVE``, ``RESOLVED_INACTIVE``, ``UNRESOLVED``) record
*presence* resolution only. ``RESOLVED_ACTIVE`` never means applicable: trigger
conditions, scope and magnitude stay unresolved for every instance, so no
authoritative modifier ledger is produced and real-root factory-efficiency
execution stays fail-closed while any required instance is UNRESOLVED (and,
in this builder, unconditionally).
"""
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_CONTRIBUTOR_COVERAGE_MATRIX"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
ACTIVE, INACTIVE, UNRESOLVED = "RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED"
COMPONENT = {
    "production_factory_max_efficiency_factor": "cap",
    "production_factory_efficiency_gain_factor": "gain",
    "production_factory_start_efficiency_factor": "start",
    "production_efficiency_cap_factor": "cap",
    "production_efficiency_gain_factor": "gain",
}
# domain -> (diagnostic name, expected classification, status field, {status: category})
DOMAIN_OWNERS = {
    "common/ideas": ("idea_save_activation", "NON_AUTHORITATIVE_IDEA_SAVE_ACTIVATION", "activation_status",
                     {"ACTIVE_EXACT_ID_MATCH": ACTIVE, "INACTIVE_EXACT_ID_ABSENT": INACTIVE}),
    "common/technologies": ("technology_save_completion", "NON_AUTHORITATIVE_TECHNOLOGY_SAVE_COMPLETION",
                            "completion_status", {"COMPLETED_EXACT_ID_MATCH": ACTIVE,
                                                  "NOT_COMPLETED_EXACT_ID_ABSENT": INACTIVE}),
    "common/dynamic_modifiers": ("dynamic_modifier_presence", "NON_AUTHORITATIVE_DYNAMIC_MODIFIER_PRESENCE",
                                 "presence_status", {"NOT_APPLIED_EXACT_COUNTRY_AND_STATE_ABSENCE": INACTIVE}),
    "common/bop": ("bop_presence", "NON_AUTHORITATIVE_BOP_PRESENCE", "presence_status",
                   {"NOT_ACTIVE_FOR_ENG_EXACT_BOP_ABSENCE": INACTIVE}),
    # presence only: the single serialized 'completed' value is not a complete set, so no INACTIVE mapping
    "common/national_focus": ("national_focus_state", "NON_AUTHORITATIVE_NATIONAL_FOCUS_STATE",
                              "completion_status", {"COMPLETED_EXACT_ID_MATCH": ACTIVE}),
    # only an empty serialized difficulty_settings list resolves a source-defined setting-scoped modifier
    "common/modifiers": ("static_modifier_state", "NON_AUTHORITATIVE_STATIC_MODIFIER_STATE",
                         "application_status", {"NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS": INACTIVE}),
    # identity matches without resolved timing/activation stay UNRESOLVED
    "common/decisions": ("decision_identity", "NON_AUTHORITATIVE_DECISION_IDENTITY_JOIN", "identity_status", {}),
    "common/country_leader": ("leader_adviser_identity", "NON_AUTHORITATIVE_LEADER_ADVISER_IDENTITY_JOIN",
                              "identity_status", {}),
}
MIO = ("mio_identity", "NON_AUTHORITATIVE_MIO_IDENTITY_JOIN")
# A022: versioned owner sets. v1 is the A012-era set (focus and static modifiers had no owner and stay
# UNRESOLVED / NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN); its output is byte-identical to the pre-A020 builder.
# v2 adds the A020 national-focus and A021 static-modifier owners and is the default.
V1_EXCLUDED_DOMAINS = frozenset({"common/national_focus", "common/modifiers"})
VERSIONS = {"v1": tuple(d for d in DOMAIN_OWNERS if d not in V1_EXCLUDED_DOMAINS), "v2": tuple(DOMAIN_OWNERS)}


def _key(row):
    return (row["path"], tuple(b["opening_line"] for b in row["brace_path"]))


def _check(diag, name, classification, snapshot):
    if (not isinstance(diag, dict) or diag.get("classification") != classification
            or diag.get("source_applicability_proven") is not False
            or diag.get("factory_efficiency_execution_authorized") is not False
            or diag.get("authoritative_modifier_ledger") is not None):
        raise ValueError("%s must be the fail-closed %s diagnostic" % (name, classification))
    if diag.get("snapshot_sha256") != snapshot:
        raise ValueError("%s snapshot hash mismatch" % name)


def build_coverage_matrix(roles, diagnostics, snapshot_sha256, version="v2"):
    """diagnostics: {diagnostic name: output}; every owner of ``version`` (VERSIONS) and MIO is required.

    ``version="v1"`` reproduces the A012 output byte-for-byte; ``"v2"`` (default) adds the A020/A021 owners.
    """
    if version not in VERSIONS:
        raise ValueError("unknown coverage matrix version")
    owners = {d: DOMAIN_OWNERS[d] for d in VERSIONS[version]}
    if (not isinstance(roles, dict) or roles.get("classification") != ROLE_CLASSIFICATION
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    if not isinstance(snapshot_sha256, str) or not snapshot_sha256:
        raise ValueError("snapshot hash required")
    indexes = {}
    for domain, (name, cls, field, _) in owners.items():
        diag = diagnostics.get(name)
        _check(diag, name, cls, snapshot_sha256)
        if diag.get("source_sha256") != roles.get("source_sha256"):
            raise ValueError("%s source hash mismatch" % name)
        idx = {}
        for r in diag["rows"]:
            k = _key(r)
            if k in idx:
                raise ValueError("%s has duplicate container rows" % name)
            idx[k] = r
        indexes[domain] = idx
    mio = diagnostics.get(MIO[0])
    _check(mio, MIO[0], MIO[1], snapshot_sha256)

    instances = []
    seen = set()
    for row in roles["rows"]:
        k = _key(row)
        if k in seen:
            raise ValueError("duplicate source container")
        seen.add(k)
        domain = row["source_domain"]
        owner = owners.get(domain)
        inst = {"family": "country_modifier_container", "source_domain": domain, "path": row["path"],
                "brace_path": [b.get("name") for b in row["brace_path"]],
                "opening_lines": list(k[1]), "modifier_keys": sorted(row["modifier_keys"]),
                "components": sorted({COMPONENT[m] for m in row["modifier_keys"] if m in COMPONENT}),
                "diagnostic": owner[0] if owner else None, "diagnostic_status": None,
                "applicability": "UNRESOLVED"}
        if owner is None:
            inst.update(category=UNRESOLVED, category_reason="NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN")
        else:
            d = indexes[domain].get(k)
            if d is None:
                inst.update(category=UNRESOLVED, category_reason="CONTAINER_MISSING_FROM_DIAGNOSTIC")
            else:
                status = d.get(owner[2])
                inst["diagnostic_status"] = status
                inst["diagnostic_reason"] = d.get(owner[2].replace("_status", "_reason"))
                cat = owner[3].get(status, UNRESOLVED)
                inst.update(category=cat, category_reason="DIAGNOSTIC_STATUS_" + str(status))
        instances.append(inst)
    for m in mio["instances"]:
        status = m.get("identity_status")
        instances.append({
            "family": "mio_line_scoped", "source_domain": "common/military_industrial_organization",
            "path": m.get("source_path"), "brace_path": [m.get("source_organization_identity"), m.get("kind"),
                                                         m.get("token")],
            "opening_lines": [m.get("source_line")], "modifier_keys": sorted(m.get("keys") or []),
            "components": sorted({COMPONENT[x] for x in m.get("keys") or [] if x in COMPONENT}),
            "numeric_save_id": m.get("numeric_save_id"), "line_ids": m.get("line_ids"),
            "diagnostic": MIO[0], "diagnostic_status": status, "applicability": "UNRESOLVED",
            # an unlocked-trait identity match does not resolve activation (equipment limits, line application)
            "category": UNRESOLVED,
            "category_reason": ("IDENTITY_MATCH_ACTIVATION_UNRESOLVED" if status == "UNLOCKED_TRAIT_EXACT_MATCH"
                                else "DIAGNOSTIC_STATUS_" + str(m.get("identity_reason")))})
    instances.sort(key=lambda i: (i["family"], i["path"] or "", tuple(x or 0 for x in i["opening_lines"]),
                                  i.get("numeric_save_id") or 0, str(i["brace_path"])))
    matrix = {}
    for i in instances:
        for comp in i["components"] or ["unclassified"]:
            cell = matrix.setdefault(comp, {}).setdefault(i["family"], {ACTIVE: 0, INACTIVE: 0, UNRESOLVED: 0})
            cell[i["category"]] += 1
    unresolved = sum(i["category"] == UNRESOLVED for i in instances)
    out = {
        "classification": CLASSIFICATION,
        "source_sha256": roles.get("source_sha256"),
        "snapshot_sha256": snapshot_sha256,
        "category_semantics": "presence resolution only; RESOLVED_ACTIVE is not applicability",
        "instances": instances,
        "instance_count": len(instances),
        "category_counts": dict(sorted(Counter(i["category"] for i in instances).items())),
        "domain_category_counts": {d: dict(sorted(c.items())) for d, c in sorted(
            _nested_counts(instances).items())},
        "component_matrix": {c: matrix[c] for c in sorted(matrix)},
        "domains_without_diagnostic": sorted({i["source_domain"] for i in instances
                                              if i["category_reason"] == "NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN"}),
        "unresolved_instance_count": unresolved,
        "all_required_contributors_resolved": unresolved == 0,
        "applicability_resolved": False,
        "real_root_factory_efficiency_execution": "FAIL_CLOSED",
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
    if version != "v1":  # v1 keeps the exact A012 key set
        out["matrix_version"] = version
        out["owner_domains"] = sorted(owners)
    return out


def _nested_counts(instances):
    out = {}
    for i in instances:
        c = out.setdefault(i["source_domain"], Counter())
        c[i["category"]] += 1
    return out
