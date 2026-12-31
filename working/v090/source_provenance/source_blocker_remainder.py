"""v0.90 blocker remainder report v3 (A027, extended by A032 and A040; diagnostics only).

Aggregates fifteen committed diagnostics into one list of every remaining reason
the factory-efficiency cap/gain/start provenance is unresolved, grouped by
contributor domain and by v3 root field, with the next evidence each needs:

* coverage matrix v2 (A022),
* tri-state evaluation of RESOLVED_ACTIVE contributors (A024),
* DLC-gated contributor bound (A025),
* serialized ruling-party leader bound (A026),
* v3 presence-aware reconciliation (A016),
* MIO efficiency bound (A028), autonomy-rule bound (A029), original_tag and
  country-variable reach (A030),
* tri-state evaluation of UNRESOLVED instances (A031),
* idea line anchoring (A033), the difficulty-modifier rule search (A034), the MIO policy site mapping (A035) and the MIO initial_trait rule (A036),
* country-leader start-date traits (A037), MIO trait activation (A038) the DLC bit-order search (A039) and the original_tag rule search (A041).

v3 also tallies, per follow-up diagnostic, the sites it resolved, bounded or left unresolved, names the backlog
capture entry where the diagnostic found no source route, and states whether the primary blocker can close.

Each v3 field gets a blocker status: ``BOUNDED_NO_EFFECT`` only where a bound
says so (with its scope and limit), else ``UNRESOLVED``. No field is ever
``RESOLVED`` here, because the reconciliation must still project all of them
as UNRESOLVED.

It resolves nothing and authorizes nothing. An input that disagrees with the
others, or carries a reason this module has no evidence requirement for, fails
closed with ``ValueError`` instead of being dropped.
"""
import json
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_V090_BLOCKER_REMAINDER"
REPORT_VERSION = 3
BOUNDED = "BOUNDED_NO_EFFECT"
UNRESOLVED = "UNRESOLVED"
BLOCKER = "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"

# (source_domain, category_reason, diagnostic_reason) -> next evidence needed.
INSTANCE_EVIDENCE = {
    ("common/country_leader", "DIAGNOSTIC_STATUS_UNRESOLVED",
     "EXACT_ID_NOT_FOUND_TRAIT_SERIALIZATION_COMPLETENESS_UNATTESTED"):
        "Source-backed proof of which serialized fields list every adviser/leader trait in force, so that "
        "an absent trait id can be read as inactive.",
    ("common/decisions", "DIAGNOSTIC_STATUS_UNRESOLVED",
     "EXACT_ID_NOT_FOUND_SERIALIZATION_COMPLETENESS_UNATTESTED"):
        "Source-backed proof that active decision modifiers are completely serialized, so that an absent "
        "decision id can be read as inactive.",
    ("common/ideas", "DIAGNOSTIC_STATUS_UNRESOLVED", None):
        "Brace-path anchoring of the modifier line to one idea id in the pinned file, then the same "
        "active-idea membership test the other idea rows use.",
    ("common/military_industrial_organization", "DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT", None):
        "Source-defined rule for when an MIO initial_trait applies (the save does not serialize it).",
    ("common/military_industrial_organization", "DIAGNOSTIC_STATUS_SELECTED_POLICY_SERIALIZATION_ABSENT", None):
        "A serialized or source-derivable selected-policy value per MIO; unlocked lists are not selection.",
    ("common/military_industrial_organization", "DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED", None):
        "Source resolution of include/override MIO structure so the modifier line maps to one MIO trait.",
    ("common/military_industrial_organization",
     "DIAGNOSTIC_STATUS_TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED", None):
        "Source-backed proof that the serialized unlocked-trait list is complete for each MIO.",
    ("common/military_industrial_organization", "IDENTITY_MATCH_ACTIVATION_UNRESOLVED", None):
        "Activation semantics for an unlocked trait (assigned design team/line), since unlocking is not use.",
    ("common/modifiers", "DIAGNOSTIC_STATUS_UNRESOLVED", "NO_SOURCE_DEFINED_APPLICATION_RULE"):
        "A source-defined rule saying when the static difficulty modifier is applied.",
    ("common/national_focus", "DIAGNOSTIC_STATUS_UNRESOLVED",
     "ABSENT_FROM_SINGLE_VALUE_COMPLETED_FIELD_COMPLETENESS_NOT_ATTESTED"):
        "A complete completed-focus history for the granting country; the single-value field cannot show absence.",
}

# v3 root field -> next evidence needed.
FIELD_EVIDENCE = {
    "active_dlc_ids": ("A source-defined bit order for the serialized DLC bitset; A039 found none in the pinned "
                       "archive (DLC_BIT_ORDER_SEARCH.md), so it must come from outside those files."),
    "active_identifiers": "A source-backed active-leader pointer rule and complete decision/conditional identities.",
    "active_persistent_effects": "Source binding of each observed flag, decision, focus and timed idea to its effect.",
    "active_subjects": "Per-subject military and civilian factory counts from an accepted pre-turn source.",
    "country_state": ("An attested original_tag value for the observed country; A041 found no source line fixing "
                      "original_tag for a static start-date country (ORIGINAL_TAG_RULE_SEARCH.md)."),
    "mio_instances": "Serialized or source-derivable selected policies and selected traits per MIO.",
    "variable_values": "A representation or source rule for the serialized array-valued country variables.",
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _site(row):
    return (row["path"], tuple(row["brace_path"]), tuple(row["components"]))


def _check_later_inputs(matrix, mio, autonomy, reach, tristate, snapshot_file_sha256,
                        snapshot_canonical_sha256):
    """A028-A031 must describe the same snapshot and the same matrix instances."""
    _require(snapshot_canonical_sha256 == matrix["snapshot_sha256"], "matrix is for a different snapshot")
    for name, report in (("MIO bound", mio), ("variable reach", reach)):
        _require(report["snapshot_sha256"] == snapshot_canonical_sha256, f"{name} is for a different snapshot")
    # A029 records the hash of the snapshot file rather than the canonical snapshot hash.
    _require(autonomy["snapshot_sha256"] == snapshot_file_sha256, "autonomy bound is for a different snapshot")

    instances = matrix["instances"]
    _require(reach["instance_count"] == len(instances), "variable reach instance count differs from the matrix")
    for row in reach["instances"]:
        i = row["instance"]
        _require(0 <= i < len(instances) and instances[i]["path"] == row["path"]
                 and instances[i]["category"] == row["category"]
                 and instances[i]["components"] == row["components"],
                 f"variable reach row {i} does not match its matrix instance")
    _require(Counter(map(_site, tristate["rows"]))
             == Counter(_site(i) for i in instances if i["category"] == UNRESOLVED),
             "UNRESOLVED tri-state rows are not the matrix's UNRESOLVED instances")


def _anchored_ideas(matrix, anchor):
    """A033 line anchoring, checked against the matrix instances it describes. Rewrites nothing."""
    _require(anchor["source_sha256"] == matrix["source_sha256"]
             and anchor["snapshot_sha256"] == matrix["snapshot_sha256"],
             "idea anchoring is for a different source or snapshot")
    instances = matrix["instances"]
    targets = {n for n, i in enumerate(instances) if i["source_domain"] == "common/ideas"
               and i["category"] == UNRESOLVED and not i["brace_path"]}
    _require({a["instance"] for a in anchor["instances"]} == targets
             and all(instances[a["instance"]]["path"] == a["path"] for a in anchor["instances"]),
             "idea anchoring does not cover exactly the unanchored idea instances")
    status = Counter(a["status"] for a in anchor["instances"])
    lines = Counter(row["status"] for a in anchor["instances"] for row in a["lines"])
    order = ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE", UNRESOLVED)
    return {"instance_status_counts": {s: status[s] for s in order},
            "line_status_counts": {s: lines[s] for s in order},
            "premise": anchor["premise"]}


def _difficulty_search(matrix, difficulty):
    """A034 reference search, checked against the matrix instances it describes. Resolves nothing."""
    _require(difficulty["source_sha256"] == matrix["source_sha256"]
             and difficulty["snapshot_sha256"] == matrix["snapshot_sha256"],
             "difficulty-modifier search is for a different source or snapshot")
    targets = sorted(i["brace_path"][0] for i in matrix["instances"] if i["source_domain"] == "common/modifiers"
                     and i["category"] == UNRESOLVED)
    _require([row["modifier"] for row in difficulty["rows"]] == targets,
             "difficulty-modifier search does not cover exactly the unresolved modifier instances")
    _require(all(row["resolved"] is False for row in difficulty["rows"]), "difficulty-modifier search resolved a site")
    references = [ref for row in difficulty["rows"] for ref in row["references"]]
    return {"reference_count": len(references),
            "other_reference_count": sum(1 for ref in references if ref["kind"] == "OTHER"),
            "members_searched": difficulty["members_searched"],
            "observed_difficulty": difficulty["observed_state"]["difficulty"]["value"]}


def _policy_sites(matrix, sites):
    """A035 policy-site mapping, checked against the matrix instances it describes. Resolves nothing."""
    _require(sites["source_sha256"] == matrix["source_sha256"]
             and sites["snapshot_sha256"] == matrix["snapshot_sha256"],
             "MIO policy site mapping is for a different source or snapshot")
    targets = sorted((i["numeric_save_id"], i["opening_lines"][0]) for i in matrix["instances"]
                     if i["category_reason"] == "DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED")
    _require(sorted((i["numeric_save_id"], i["line"]) for i in sites["instances"]) == targets,
             "MIO policy site mapping does not cover exactly the unresolved structure instances")
    return {"instance_count": sites["instance_count"], "distinct_source_sites": sites["distinct_source_sites"],
            "identity_status_counts": sites["identity_status_counts"],
            "line_scope_counts": sites["line_scope_counts"]}


def _initial_trait_rule(matrix, rule):
    """A036 initial_trait rule, checked against the matrix instances it describes. Resolves nothing."""
    _require(rule["source_sha256"] == matrix["source_sha256"]
             and rule["snapshot_sha256"] == matrix["snapshot_sha256"],
             "MIO initial_trait rule is for a different source or snapshot")
    targets = sorted((i["numeric_save_id"], i["path"], i["opening_lines"][0]) for i in matrix["instances"]
                     if i["category_reason"] == "DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT")
    _require(sorted((s["numeric_save_id"], s["path"], s["line"]) for s in rule["sites"]) == targets,
             "MIO initial_trait rule does not cover exactly the unresolved initial_trait instances")
    return {"rule_status": rule["rule_status"], "site_count": rule["site_count"],
            "outcome_counts": rule["outcome_counts"]}


def _trait_activation(matrix, report):
    """A038 unlocked-trait activation diagnostic, checked against the matrix sites it describes. Resolves nothing."""
    _require(report["classification"] == "NON_AUTHORITATIVE_MIO_TRAIT_ACTIVATION"
             and report["source_sha256"] == matrix["source_sha256"]
             and report["snapshot_sha256"] == matrix["snapshot_sha256"],
             "MIO trait activation report is for a different source or snapshot")
    targets = sorted((i["numeric_save_id"], i["path"], i["opening_lines"][0]) for i in matrix["instances"]
                     if i["category_reason"] == "IDENTITY_MATCH_ACTIVATION_UNRESOLVED")
    _require(sorted((s["numeric_save_id"], s["path"], s["line"]) for s in report["sites"]) == targets,
             "MIO trait activation report does not cover exactly the IDENTITY_MATCH_ACTIVATION_UNRESOLVED instances")
    _require(report["source_applicability_proven"] is False and report["authoritative_modifier_ledger"] is None,
             "MIO trait activation report claims more than a diagnostic")
    return {"rule_status": report["rule_status"], "site_count": report["site_count"],
            "outcome_counts": report["outcome_counts"]}


def _start_traits(matrix, report, snapshot_canonical_sha256):
    """A037 start-date trait classification, checked against the matrix sites it describes. Resolves nothing."""
    _require(report["classification"] == "NON_AUTHORITATIVE_COUNTRY_LEADER_START_TRAITS", "wrong A037 report")
    _require(report["snapshot_sha256"] == snapshot_canonical_sha256 == matrix["snapshot_sha256"]
             and report["source_sha256"] == matrix["source_sha256"], "A037 report is for a different snapshot or source")
    sites = [(n, i["brace_path"][-1]) for n, i in enumerate(matrix["instances"])
             if i["source_domain"] == "common/country_leader"]
    _require([(r["instance"], r["trait_id"]) for r in report["rows"]] == sites,
             "A037 rows are not the matrix's common/country_leader sites")
    counts = Counter(r["classification"] for r in report["rows"])
    _require(dict(counts) == {k: v for k, v in report["counts"].items() if v}
             and report["site_count"] == len(sites), "A037 counts disagree with its rows")
    return {"site_count": report["site_count"], "counts": report["counts"], "country": report["country"],
            "snapshot_date": report["snapshot_date"], "limit": report["limits"][2]}


# (item, backlog entry, diagnostic that found no source route, what the capture would settle)
CAPTURE_ROUTES = (
    ("v3 field active_dlc_ids", "CAP-008", "A039", "the bit order of the serialized DLC bitset"),
    ("v3 field country_state", "CAP-017", "A041", "the observed country's original_tag"),
    ("common/modifiers difficulty sites", "CAP-014", "A034", "which difficulty container is applied and to whom"),
    ("common/military_industrial_organization policy sites", "CAP-015", "A035",
     "whether a production stat under equipment_bonus is applied"),
)


def _dlc_search(search):
    """A039 archive search. Resolves nothing."""
    _require(search["classification"] == "NON_AUTHORITATIVE_DLC_BIT_ORDER_SEARCH", "wrong A039 report")
    _require(search["active_dlc_ids_status"] == UNRESOLVED and search["source_defined_bit_order_found"] is False
             and not search["attested_dlc_ids"], "A039 report attests a DLC identity; update this report")
    return {"bitset": search["bitset"]["value"], "text_members_scanned": search["searched"]["text_members_scanned"],
            "source_defined_bit_order_found": False, "active_dlc_ids_status": UNRESOLVED}


def _dlc_unanchored(dlc, report):
    """A042 classification of the sites A025 could not anchor, checked against A025's own list. Resolves nothing."""
    _require(report["classification"] == "NON_AUTHORITATIVE_DLC_UNANCHORED_SITE_CLASSIFICATION", "wrong A042 report")
    _require(report["source_applicability_proven"] is False and report["factory_efficiency_execution_authorized"] is False,
             "A042 report is not fail-closed")
    _require(report["source_sha256"] == dlc["source_sha256"] and report["snapshot_sha256"] == dlc["snapshot_sha256"],
             "A042 report identity differs from A025")
    mine = sorted((r["path"], tuple(r["matrix_brace_path"])) for r in report["rows"])
    theirs = sorted((u["path"], tuple(u["brace_path"])) for u in dlc["unanchored_instances"])
    _require(mine == theirs and report["site_count"] == len(mine) == dlc["unanchored_instance_count"],
             "A042 sites do not match the A025 unanchored instances")
    counts = report["classification_counts"]
    _require(sum(counts.values()) == report["site_count"]
             and all(counts[c] == sum(1 for r in report["rows"] if r["classification"] == c) for c in counts),
             "A042 counts disagree with its rows")
    return {"site_count": report["site_count"], "classification_counts": dict(counts),
            "distinct_has_dlc_names_enclosing": list(report["distinct_has_dlc_names_enclosing"])}


def _original_tag_search(search, reach):
    """A041 original_tag rule search, checked against the A030 sites it describes. Resolves nothing."""
    _require(search["classification"] == "NON_AUTHORITATIVE_ORIGINAL_TAG_RULE_SEARCH", "wrong A041 report")
    _require(search["original_tag_status"] == UNRESOLVED and search["attested_original_tag"] is None
             and search["source_defined_rule_found"] is False,
             "A041 report attests an original_tag; update this report")
    expected = sorted(reach["summary"]["original_tag"]["unresolved_instances"])
    _require(sorted(s["instance"] for s in search["sites"]) == expected,
             "A041 sites do not match the A030 unresolved original_tag sites")
    counts = search["counts"]
    _require(counts["sites"] == len(expected) and counts["identical_under_every_candidate"]
             + counts["value_dependent"] == counts["sites"], "A041 counts disagree with its sites")
    return {"counts": counts, "source_defined_rule_found": False, "original_tag_status": UNRESOLVED}


def _follow_ups(anchored, searched, mapped, ruled, starts, activated, domains, v3_fields, tagged):
    """Per diagnostic A033-A041: sites = resolved + bounded + unresolved. "Resolved" is presence only; "bounded" is a
    source condition that excludes an effect at diagnostic level. No matrix row is rewritten."""
    def next_for(domain, needle):
        found = [g["next_evidence"] for g in domains[domain]["unresolved_reasons"]
                 if needle in (g["category_reason"], g["diagnostic_reason"])]
        _require(len(found) == 1, f"no single {needle} group in {domain}")
        return found[0]

    mio = "common/military_industrial_organization"
    status, traits = anchored["instance_status_counts"], starts["counts"]
    rule, active = ruled["outcome_counts"], activated["outcome_counts"]
    rows = [
        ("A033", "common/ideas", sum(status.values()), status["RESOLVED_ACTIVE"] + status["RESOLVED_INACTIVE"], 0,
         "Presence is settled; applicability, magnitude and stacking as for every site."),
        ("A034", "common/modifiers", domains["common/modifiers"]["category_counts"][UNRESOLVED], 0, 0,
         next_for("common/modifiers", "NO_SOURCE_DEFINED_APPLICATION_RULE")),
        ("A035", mio, mapped["instance_count"], 0,
         sum(mapped["line_scope_counts"].get(k, 0)
             for k in ("NO_SERIALIZED_LINE", "NO_SERIALIZED_LINE_IN_NAMED_SCOPE")),
         next_for(mio, "DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED")),
        ("A036", mio, ruled["site_count"], 0,
         rule.get("SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE", 0)
         + rule.get("REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE", 0),
         next_for(mio, "DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT")),
        ("A037", "common/country_leader", starts["site_count"], 0, traits.get("SOURCE_ABSENT_AT_START", 0),
         next_for("common/country_leader", "EXACT_ID_NOT_FOUND_TRAIT_SERIALIZATION_COMPLETENESS_UNATTESTED")),
        ("A038", mio, activated["site_count"], 0, active.get("UNLOCKED_BUT_SERIALIZED_LINES_OUTSIDE_SCOPE", 0),
         next_for(mio, "IDENTITY_MATCH_ACTIVATION_UNRESOLVED")),
        ("A039", "v3 field active_dlc_ids", 0, 0, 0, v3_fields["active_dlc_ids"]["next_evidence"]),
        ("A041", "v3 field country_state", tagged["counts"]["sites"], 0, tagged["counts"]["bounded_determinate"],
         v3_fields["country_state"]["next_evidence"]),
    ]
    return [{"task": task, "scope": scope, "sites": sites, "resolved": resolved, "bounded": bounded,
             "unresolved": sites - resolved - bounded, "next_evidence": evidence}
            for task, scope, sites, resolved, bounded, evidence in rows]


def _by_domain(follow_ups, domains):
    """Roll A033-A038 up per matrix domain. Their site sets are disjoint; A039 and A041 concern v3 fields only."""
    rows = []
    for name, domain in domains.items():
        before = domain["category_counts"][UNRESOLVED]
        if not before:
            continue
        hits = [f for f in follow_ups if f["scope"] == name]
        resolved, bounded = (sum(f[key] for f in hits) for key in ("resolved", "bounded"))
        _require(resolved + bounded <= before, f"follow-ups exceed the unresolved sites of {name}")
        rows.append({"domain": name, "matrix_unresolved": before, "tasks": [f["task"] for f in hits],
                     "resolved": resolved, "bounded": bounded, "still_unresolved": before - resolved - bounded,
                     "capture_ids": [cap for item, cap, _, _ in CAPTURE_ROUTES if item.startswith(name + " ")]})
    return rows


def _by_field(v3_fields):
    """A039 and A041 are the A033-A041 diagnostics aimed at a v3 root field, and neither resolved one."""
    return [{"field": name, "blocker_status": field["blocker_status"],
             "tasks": {"active_dlc_ids": ["A039"], "country_state": ["A041"]}.get(name, []),
             "capture_ids": [cap for item, cap, _, _ in CAPTURE_ROUTES if item == f"v3 field {name}"]}
            for name, field in v3_fields.items()]


def _unresolved_reaching(reach, kind):
    return sum(1 for row in reach["instances"] if row["category"] == UNRESOLVED
               and any(ref["gating"] and ref["kind"] == kind for ref in row["references"]))


def _field_statuses(dlc, leader, mio, autonomy, reach, tristate):
    """v3 field -> (blocker status, evidence, limit), each read from the inputs."""
    truth = Counter(r["truth"] for r in tristate["rows"])
    dlc_open = sum(dlc["gated_by_matrix_category"][c] for c in ("RESOLVED_ACTIVE", "UNRESOLVED"))
    dlc_bounded = dlc_open == 0 and dlc["unanchored_instance_count"] == 0
    subjects = autonomy["active_subjects_effect_on_factory_efficiency_via_autonomy_rules"]
    counts = mio["counts"]
    return {
        "active_dlc_ids": (
            BOUNDED if dlc_bounded else UNRESOLVED,
            f"A025: {dlc['gated_instance_count']} sites reference has_dlc, {dlc_open} of them active or "
            f"unresolved; {dlc['unanchored_instance_count']} sites could not be anchored.",
            "An unanchored site may be DLC-gated, and a lexical has_dlc is not proof of gating."),
        "active_identifiers": (
            UNRESOLVED,
            f"A026: {leader['bound_status']} (active country-leader traits only).",
            "The leader pointer and decision/conditional identities stay unresolved."),
        "active_persistent_effects": (
            UNRESOLVED,
            f"A031: of {len(tristate['rows'])} unresolved sites {truth['TRUE']} are TRUE, {truth['FALSE']} FALSE "
            f"and {truth['UNKNOWN']} UNKNOWN against observed flags, decisions, focuses and ideas.",
            "FALSE uses the matrix's reading that the observed idea list is complete."),
        "active_subjects": (
            BOUNDED if subjects == "BOUNDED_NONE" else UNRESOLVED,
            f"A029: {subjects} for {autonomy['observed_relation_count']} observed relations; "
            f"{autonomy['autonomy_states_scanned']} autonomy states scanned, "
            f"{len(autonomy['autonomy_states_with_any_efficiency_key'])} with any efficiency key.",
            "Autonomy state definitions only: content merely conditional on having subjects is not examined, "
            "and the field itself stays UNRESOLVED in v3."),
        "country_state": (
            BOUNDED if reach["country_state_original_tag"] == BOUNDED else UNRESOLVED,
            f"A030: original_tag is gating for {reach['summary']['original_tag']['instances']} sites, "
            f"{_unresolved_reaching(reach, 'original_tag')} of them unresolved.",
            "Conditions are not evaluated."),
        "mio_instances": (
            BOUNDED if counts["with_alternatives"] == 0 else UNRESOLVED,
            f"A028: {counts['bounded_none']} of {counts['organizations']} serialized organisations are bounded "
            f"to none; {counts['with_alternatives']} keep efficiency alternatives.",
            "Selected traits and policies are not serialized; allowed_policies completeness is not attested."),
        "variable_values": (
            BOUNDED if reach["variable_values"] == BOUNDED else UNRESOLVED,
            f"A030: country variables are gating for {reach['summary']['country_variable']['instances']} sites, "
            f"{_unresolved_reaching(reach, 'country_variable')} of them unresolved.",
            "Conditions are not evaluated."),
    }


def build_report(matrix, condition_eval, dlc, leader, reconciliation, mio, autonomy, reach, tristate,
                 anchor, difficulty, policy_sites, initial_trait, start_traits, trait_activation, dlc_search,
                 original_tag_search, dlc_unanchored, *,
                 snapshot_file_sha256,
                 snapshot_canonical_sha256):
    """Combine the parsed input reports (A042 classification last). Pure; raises ValueError on inconsistency."""
    for key in ("source_sha256", "snapshot_sha256"):
        values = {r[key] for r in (matrix, condition_eval, dlc, leader, tristate)}
        _require(len(values) == 1, f"inputs disagree on {key}: {sorted(values)}")
    _check_later_inputs(matrix, mio, autonomy, reach, tristate, snapshot_file_sha256,
                        snapshot_canonical_sha256)
    _require(reconciliation["source_snapshot_fingerprint"].startswith(
        "v090preturn-" + matrix["snapshot_sha256"][:40]), "v3 reconciliation is for a different snapshot")

    anchored = _anchored_ideas(matrix, anchor)
    searched = _difficulty_search(matrix, difficulty)
    mapped = _policy_sites(matrix, policy_sites)
    ruled = _initial_trait_rule(matrix, initial_trait)
    starts = _start_traits(matrix, start_traits, snapshot_canonical_sha256)
    activated = _trait_activation(matrix, trait_activation)
    dlc_searched = _dlc_search(dlc_search)
    unanchored = _dlc_unanchored(dlc, dlc_unanchored)
    tagged = _original_tag_search(original_tag_search, reach)
    instances = matrix["instances"]
    by_category = Counter(i["category"] for i in instances)
    _require(dict(by_category) == {k: v for k, v in matrix["category_counts"].items() if v},
             "matrix category_counts disagree with its instances")
    _require(len(condition_eval["rows"]) == by_category["RESOLVED_ACTIVE"],
             "condition evaluation does not cover the RESOLVED_ACTIVE instances")
    _require(dlc["matrix_instance_count"] == len(instances) == condition_eval["matrix_instance_count"],
             "inputs disagree on the matrix instance count")

    domains = {}
    for domain in sorted({i["source_domain"] for i in instances}):
        rows = [i for i in instances if i["source_domain"] == domain]
        counts = Counter(i["category"] for i in rows)
        groups = {}
        for row in (i for i in rows if i["category"] == "UNRESOLVED"):
            key = (domain, row["category_reason"], row.get("diagnostic_reason"))
            _require(key in INSTANCE_EVIDENCE, f"no evidence requirement recorded for {key}")
            groups.setdefault(key, []).append(row)
        reasons = []
        for key in sorted(groups, key=lambda k: (k[1], k[2] or "")):
            members = groups[key]
            reasons.append({
                "category_reason": key[1],
                "diagnostic": members[0]["diagnostic"],
                "diagnostic_reason": key[2],
                "instance_count": len(members),
                "component_counts": dict(sorted(Counter(c for m in members for c in m["components"]).items())),
                "next_evidence": INSTANCE_EVIDENCE[key],
            })
        if domain == "common/modifiers":
            for reason in reasons:
                if reason["diagnostic_reason"] != "NO_SOURCE_DEFINED_APPLICATION_RULE":
                    continue
                reason["reference_search"] = searched
                if searched["other_reference_count"] == 0:
                    reason["next_evidence"] = (
                        f"A034 searched {searched['members_searched']} pinned files: the "
                        f"{searched['reference_count']} references are definitions and display names only, so no "
                        "further search of this source helps. Needs a gameplay observation or a source outside the "
                        f"pinned zip saying which container difficulty '{searched['observed_difficulty']}' applies "
                        "and to whom (CAPTURE_BACKLOG CAP-014).")
        if domain == "common/military_industrial_organization":
            for reason in reasons:
                if reason["category_reason"] != "DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED":
                    continue
                reason["site_mapping"] = mapped
                if mapped["identity_status_counts"] == {"MAPPED_TO_POLICY_EQUIPMENT_SCOPE": mapped["instance_count"]}:
                    scope = mapped["line_scope_counts"]
                    reason["next_evidence"] = (
                        f"None for identity: A035 maps the {mapped['instance_count']} sites to "
                        f"{mapped['distinct_source_sites']} policy lines (no traits). "
                        f"{scope.get('SERIALIZED_LINE_IN_NAMED_SCOPE', 0)} sites have a serialized line in the named "
                        "equipment scope. Needs the selected policy, and a source-defined rule or gameplay "
                        "observation saying whether a production stat under equipment_bonus applies "
                        "(CAPTURE_BACKLOG CAP-015).")
        if domain == "common/military_industrial_organization":
            for reason in reasons:
                if reason["category_reason"] != "DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT":
                    continue
                reason["initial_trait_rule"] = ruled
                if ruled["rule_status"] == "SOURCE_STATES_CONDITIONAL_RULE":
                    outcomes = ruled["outcome_counts"]
                    reason["next_evidence"] = (
                        "A036 found the source rule (unlocked from the start; production bonus applies to an "
                        "assigned line in scope): "
                        f"{outcomes.get('SOURCE_CONDITIONS_MET_FOR_A_SERIALIZED_LINE', 0)} site meets it, "
                        f"{outcomes.get('SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE', 0)} has its line outside the "
                        f"scope, {outcomes.get('REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE', 0)} is replaced by an "
                        "override. Needs magnitude and stacking rules, and an audited promotion of the statuses.")
        if domain == "common/military_industrial_organization":
            for reason in reasons:
                if reason["category_reason"] != "IDENTITY_MATCH_ACTIVATION_UNRESOLVED":
                    continue
                reason["trait_activation"] = activated
                if activated["rule_status"] == "SOURCE_STATES_CONDITIONAL_RULE":
                    outcomes = activated["outcome_counts"]
                    reason["next_evidence"] = (
                        "A038 found the source rule (a trait's production bonus applies when the trait is unlocked and "
                        "the MIO is assigned to a production line within the equipment scope): "
                        f"{outcomes.get('UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE', 0)} site(s) have a serialized assigned "
                        f"line in scope, {outcomes.get('UNLOCKED_BUT_SERIALIZED_LINES_OUTSIDE_SCOPE', 0)} have every "
                        f"line outside it, {outcomes.get('UNRESOLVED', 0)} stay unresolved (unknown equipment scope "
                        "word, an including-organisation override or no observed assignment). Needs magnitude and "
                        "stacking rules, completeness of the unlocked list, and an audited promotion of the statuses.")
        if domain == "common/ideas":
            counts_by = anchored["instance_status_counts"]
            for reason in reasons:
                if reason["diagnostic"] != "idea_save_activation":
                    continue
                reason["anchored_presence"] = anchored
                if counts_by[UNRESOLVED] == 0:
                    reason["next_evidence"] = (
                        f"None for presence: A033 anchored all {sum(anchored['line_status_counts'].values())} "
                        f"modifier lines ({counts_by['RESOLVED_INACTIVE']} sites inactive, "
                        f"{counts_by['RESOLVED_ACTIVE']} active). The matrix rows are not rewritten; "
                        "applicability stays unresolved as for every site.")
        rows_truth = Counter(r["truth"] for r in tristate["rows"] if r["source_domain"] == domain)
        domains[domain] = {
            "instance_count": len(rows),
            "unresolved_tristate": {t: rows_truth[t] for t in ("TRUE", "FALSE", "UNKNOWN")},
            "category_counts": {c: counts[c] for c in ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED")},
            "unresolved_reasons": reasons,
        }

    truth = Counter(r["condition_truth"] for r in condition_eval["rows"])
    active = [{"path": r["path"], "brace_path": r["brace_path"], "components": r["components"],
               "condition_truth": r["condition_truth"], "magnitude_and_stacking": r["magnitude_and_stacking"],
               "applicability": r["applicability"]} for r in condition_eval["rows"]]

    fields = reconciliation["fields"]
    _require(len(fields) == reconciliation["unresolved_field_count"],
             "v3 reconciliation field count disagrees with its fields")
    statuses = _field_statuses(dlc, leader, mio, autonomy, reach, tristate)
    v3_fields = {}
    for name in sorted(fields):
        state = fields[name]["v3_projection_presence_state"]
        _require(state == "UNRESOLVED", f"v3 field {name} is no longer UNRESOLVED; update this report")
        _require(name in FIELD_EVIDENCE, f"no evidence requirement recorded for v3 field {name}")
        v3_fields[name] = {
            "v3_presence_state": state,
            "reason": fields[name]["v2_blocking_reason"],
            "next_evidence": FIELD_EVIDENCE[name],
        }
        status, evidence, limit = statuses[name]
        v3_fields[name].update(blocker_status=status, bound_evidence=evidence, bound_limit=limit)
        if status == BOUNDED:
            v3_fields[name]["next_evidence"] = "None for factory efficiency within the stated limit."

    leader_traits = {t for row in leader["leaders"] for t in row["candidate_trait_ids"]}
    overlap = sum(1 for i in instances if i["source_domain"] == "common/country_leader"
                  and leader_traits & set(i["brace_path"]))
    bounds = {
        "dlc": {
            "active_dlc_ids_status": dlc["active_dlc_ids_status"],
            "gated_instance_count": dlc["gated_instance_count"],
            "gated_by_matrix_category": dlc["gated_by_matrix_category"],
            "unanchored_instance_count": dlc["unanchored_instance_count"],
            "a042_unanchored_sites": unanchored,
            "limit": dlc["bound"]["statement"],
            "bit_order_search": dlc_searched,
            "original_tag_search": tagged,
        },
        "country_leader": {
            "bound_status": leader["bound_status"],
            "active_country_leader_pointer": leader["active_country_leader_pointer"],
            "matrix_instances_on_a_serialized_leader_trait": overlap,
            "start_traits": starts,
            "premise": leader["premise"],
            "scope": leader["scope"],
        },
    }

    unresolved = by_category["UNRESOLVED"]
    unresolved_truth = Counter(r["truth"] for r in tristate["rows"])
    field_status = Counter(f["blocker_status"] for f in v3_fields.values())
    follow_ups = _follow_ups(anchored, searched, mapped, ruled, starts, activated, domains, v3_fields, tagged)
    open_fields = [n for n, f in v3_fields.items() if f["blocker_status"] == UNRESOLVED]
    by_domain = _by_domain(follow_ups, domains)
    closure = {
        "can_close": False,
        "condition": "Every required contributor is independently source-resolved.",
        "statement": f"{BLOCKER} cannot be closed: {unresolved} contributor sites and {len(open_fields)} v3 fields "
                     f"are unresolved for it, the {truth['TRUE']} active contributors with a TRUE condition have no resolved "
                     "magnitude or stacking, and no diagnostic attests the contributor domain complete.",
        "can_still_change_start_provenance": {
            "unresolved_sites_by_domain": {n: d["category_counts"][UNRESOLVED] for n, d in domains.items()
                                           if d["category_counts"][UNRESOLVED]},
            "unresolved_v3_fields": open_fields,
            "active_contributors_without_magnitude": len(active),
        },
    }
    return {
        "classification": CLASSIFICATION,
        "report_version": REPORT_VERSION,
        "source_sha256": matrix["source_sha256"],
        "snapshot_sha256": matrix["snapshot_sha256"],
        "primary_blocker": BLOCKER,
        "primary_blocker_status": "OPEN",
        "factory_efficiency_execution_authorized": False,
        "source_applicability_proven": False,
        "all_required_contributors_resolved": False,
        "authoritative_modifier_ledger": None,
        "totals": {
            "matrix_instances": len(instances),
            "resolved_active": by_category["RESOLVED_ACTIVE"],
            "resolved_inactive": by_category["RESOLVED_INACTIVE"],
            "unresolved": unresolved,
            "applicability_unresolved": sum(1 for i in instances if i["applicability"] == "UNRESOLVED"),
            "v3_unresolved_fields": len(v3_fields),
            "v3_field_blocker_status": {s: field_status[s] for s in ("RESOLVED", BOUNDED, UNRESOLVED)},
            "unresolved_sites_tristate": {t: unresolved_truth[t] for t in ("TRUE", "FALSE", "UNKNOWN")},
            "unresolved_sites_anchored_by_presence": {
                s: anchored["instance_status_counts"][s] for s in ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE")},
        },
        "cross_cutting_reasons": [
            {"id": "APPLICABILITY_NOT_PROVEN",
             "statement": "Every matrix instance still carries applicability UNRESOLVED; RESOLVED_ACTIVE and "
                          "RESOLVED_INACTIVE are presence results only.",
             "next_evidence": "Source-defined scope and applicability rules for each contributor family."},
            {"id": "MAGNITUDE_AND_STACKING_NOT_RESOLVED",
             "statement": f"{truth['TRUE']} active contributors have a TRUE gating condition, "
                          f"{truth['FALSE']} FALSE and {truth['UNKNOWN']} UNKNOWN; none has a resolved "
                          "magnitude or stacking order.",
             "next_evidence": "Source-defined magnitude, stacking and rounding for cap, gain and start."},
            {"id": "DOMAIN_COMPLETENESS_UNATTESTED",
             "statement": f"No diagnostic proves that the {len(instances)} located source sites are every "
                          "contributor that could be in force.",
             "next_evidence": "An attested contributor-domain inventory, including runtime and script-added "
                              "modifiers."},
        ],
        "domains": domains,
        "active_contributors": active,
        "v3_fields": v3_fields,
        "bounds": bounds,
        "follow_ups": follow_ups,
        "follow_ups_by_domain": by_domain,
        "follow_ups_by_v3_field": _by_field(v3_fields),
        "capture_routes": [{"item": item, "capture_id": cap, "diagnostic": task, "would_settle": what,
                            "blocks_approximation_work": False} for item, cap, task, what in CAPTURE_ROUTES],
        "primary_blocker_closure": closure,
    }


def dumps(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def render_markdown(r):
    t = r["totals"]
    s, u = t["v3_field_blocker_status"], t["unresolved_sites_tristate"]
    out = [
        "# v0.90 blocker remainder v3 (A027, A032-A040)", "",
        f"Classification: `{r['classification']}`. Summary of existing diagnostics: it resolves nothing and "
        f"authorizes no execution. Primary blocker `{r['primary_blocker']}` stays **{r['primary_blocker_status']}**.",
        "",
        f"{t['matrix_instances']} contributor source sites: {t['resolved_active']} resolved active, "
        f"{t['resolved_inactive']} resolved inactive, **{t['unresolved']} unresolved**. "
        f"{t['v3_unresolved_fields']} v3 root fields unresolved.",
        "",
        f"For this blocker: {s['RESOLVED']} v3 fields resolved, {s['BOUNDED_NO_EFFECT']} bounded to no effect, "
        f"{s['UNRESOLVED']} unresolved. Of the unresolved sites, observed pre-turn state makes {u['TRUE']} TRUE, "
        f"{u['FALSE']} FALSE and {u['UNKNOWN']} UNKNOWN (matrix categories are not rewritten). Not every "
        "contributor is bounded or resolved, so no ledger attempt is in scope.",
        "",
        f"A033 line anchoring of the unresolved idea sites: "
        f"{t['unresolved_sites_anchored_by_presence']['RESOLVED_INACTIVE']} inactive and "
        f"{t['unresolved_sites_anchored_by_presence']['RESOLVED_ACTIVE']} active by presence "
        "(counted above as unresolved because the matrix rows are not rewritten).",
        "", "## Can the primary blocker close?", "",
        f"**{'Yes' if r['primary_blocker_closure']['can_close'] else 'No'}.** "
        f"{r['primary_blocker_closure']['statement']}",
        "", "## What A033-A041 changed", "",
        "Sites = resolved (presence only) + bounded (a source condition excludes an effect, diagnostic level) + "
        "unresolved. Matrix rows are not rewritten.", "",
        "| Task | Scope | Sites | Resolved | Bounded | Unresolved | Next evidence |", "|---|---|---|---|---|---|---|",
        *[f"| {f['task']} | `{f['scope']}` | {f['sites']} | {f['resolved']} | {f['bounded']} | {f['unresolved']} | "
          f"{f['next_evidence']} |" for f in r["follow_ups"]],
        "", "### By domain", "",
        "Bounds are diagnostic-level. The MIO line-scope bounds (A035, A036) cover serialized pre-turn lines only, and "
        "the country-leader bound (A037) covers source reachability at the scenario start.", "",
        "| Domain | Unresolved in matrix | Tasks | Resolved | Bounded | Still unresolved | Capture entry |",
        "|---|---|---|---|---|---|---|",
        *[f"| `{d['domain']}` | {d['matrix_unresolved']} | {', '.join(d['tasks']) or '—'} | {d['resolved']} | "
          f"{d['bounded']} | {d['still_unresolved']} | {', '.join(d['capture_ids']) or 'none'} |"
          for d in r["follow_ups_by_domain"]],
        "", "### By v3 root field", "",
        "| Field | Blocker status | Task | Resolved by A033-A041 | Capture entry |", "|---|---|---|---|---|",
        *[f"| `{f['field']}` | {f['blocker_status']} | {', '.join(f['tasks']) or '—'} | no | "
          f"{', '.join(f['capture_ids']) or 'none'} |" for f in r["follow_ups_by_v3_field"]],
        "", "## Capture entries (only where a diagnostic found no source route)", "",
        "Each is in `CAPTURE_BACKLOG.json` and blocks no approximation work. For every other unresolved item a source "
        "or decoder route has not been shown exhausted, so no capture entry is added.", "",
        *[f"- {c['capture_id']} ({c['diagnostic']}): {c['item']} — {c['would_settle']}." for c in r["capture_routes"]],
        "", "## Reasons that apply to everything", "",
    ]
    for c in r["cross_cutting_reasons"]:
        out.append(f"- **{c['id']}** — {c['statement']} Needs: {c['next_evidence']}")
    out += ["", "## Unresolved contributors by domain", "",
            "| Domain | Sites | Unresolved | Why | Count | Next evidence |", "|---|---|---|---|---|---|"]
    for name, d in r["domains"].items():
        head = f"`{name}` | {d['instance_count']} | {d['category_counts']['UNRESOLVED']}"
        if not d["unresolved_reasons"]:
            out.append(f"| {head} | none by presence (applicability still unresolved) | 0 | — |")
        for g in d["unresolved_reasons"]:
            why = g["diagnostic_reason"] or g["category_reason"]
            out.append(f"| {head} | `{why}` | {g['instance_count']} | {g['next_evidence']} |")
    out += ["", "## v3 root fields", "",
            "All are still UNRESOLVED in the v3 contract. The status column is about this blocker only.", "",
            "| Field | Blocker status | Bound evidence | Limit | Next evidence |", "|---|---|---|---|---|"]
    for name, f in r["v3_fields"].items():
        out.append(f"| `{name}` | **{f['blocker_status']}** | {f['bound_evidence']} | {f['bound_limit']} | "
                   f"{f['next_evidence']} |")
    out += ["", "Why each field is v3-blocked:", ""]
    out += [f"- `{name}`: {f['reason']}" for name, f in r["v3_fields"].items()]
    dlc, lead = r["bounds"]["dlc"], r["bounds"]["country_leader"]
    out += ["", "## What is already bounded", "",
            f"- DLC: {dlc['gated_instance_count']} sites reference `has_dlc` "
            f"({dlc['gated_by_matrix_category']}); {dlc['unanchored_instance_count']} sites could not be "
            f"anchored by the scan (A042 classified them lexically: {dlc['a042_unanchored_sites']['classification_counts']}; "
            f"structure only, active_dlc_ids stays unresolved). {dlc['limit']}",
            f"- Active leader: `{lead['bound_status']}`; {lead['matrix_instances_on_a_serialized_leader_trait']} "
            f"matrix sites sit on a serialized leader trait. {lead['premise']} {lead['scope']}",
            f"- Start-date traits (A037): of {lead['start_traits']['site_count']} country_leader sites, "
            f"{lead['start_traits']['counts']['SOURCE_PRESENT_AT_START']} SOURCE_PRESENT_AT_START, "
            f"{lead['start_traits']['counts']['SOURCE_ABSENT_AT_START']} SOURCE_ABSENT_AT_START, "
            f"{lead['start_traits']['counts']['UNRESOLVED']} UNRESOLVED for {lead['start_traits']['country']} at "
            f"{lead['start_traits']['snapshot_date']}. {lead['start_traits']['limit']} The matrix rows are not rewritten.", ""]
    return "\n".join(out)
