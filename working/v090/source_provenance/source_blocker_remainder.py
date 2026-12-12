"""v0.90 blocker remainder report (A027, diagnostics only).

Aggregates five committed diagnostics into one list of every remaining reason
the factory-efficiency cap/gain/start provenance is unresolved, grouped by
contributor domain and by v3 root field, with the next evidence each needs:

* coverage matrix v2 (A022),
* tri-state evaluation of RESOLVED_ACTIVE contributors (A024),
* DLC-gated contributor bound (A025),
* serialized ruling-party leader bound (A026),
* v3 presence-aware reconciliation (A016).

It resolves nothing and authorizes nothing. An input that disagrees with the
others, or carries a reason this module has no evidence requirement for, fails
closed with ``ValueError`` instead of being dropped.
"""
import json
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_V090_BLOCKER_REMAINDER"
REPORT_VERSION = 1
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
    "active_dlc_ids": "A source-defined bit order for the serialized DLC bitset.",
    "active_identifiers": "A source-backed active-leader pointer rule and complete decision/conditional identities.",
    "active_persistent_effects": "Source binding of each observed flag, decision, focus and timed idea to its effect.",
    "active_subjects": "Per-subject military and civilian factory counts from an accepted pre-turn source.",
    "country_state": "An attested original_tag value for the observed country.",
    "mio_instances": "Serialized or source-derivable selected policies and selected traits per MIO.",
    "variable_values": "A representation or source rule for the serialized array-valued country variables.",
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def build_report(matrix, condition_eval, dlc, leader, reconciliation):
    """Combine the five parsed input reports. Pure; raises ValueError on inconsistency."""
    for key in ("source_sha256", "snapshot_sha256"):
        values = {r[key] for r in (matrix, condition_eval, dlc, leader)}
        _require(len(values) == 1, f"inputs disagree on {key}: {sorted(values)}")
    _require(reconciliation["source_snapshot_fingerprint"].startswith(
        "v090preturn-" + matrix["snapshot_sha256"][:40]), "v3 reconciliation is for a different snapshot")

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
        domains[domain] = {
            "instance_count": len(rows),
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

    leader_traits = {t for row in leader["leaders"] for t in row["candidate_trait_ids"]}
    overlap = sum(1 for i in instances if i["source_domain"] == "common/country_leader"
                  and leader_traits & set(i["brace_path"]))
    bounds = {
        "dlc": {
            "active_dlc_ids_status": dlc["active_dlc_ids_status"],
            "gated_instance_count": dlc["gated_instance_count"],
            "gated_by_matrix_category": dlc["gated_by_matrix_category"],
            "unanchored_instance_count": dlc["unanchored_instance_count"],
            "limit": dlc["bound"]["statement"],
        },
        "country_leader": {
            "bound_status": leader["bound_status"],
            "active_country_leader_pointer": leader["active_country_leader_pointer"],
            "matrix_instances_on_a_serialized_leader_trait": overlap,
            "premise": leader["premise"],
            "scope": leader["scope"],
        },
    }

    unresolved = by_category["UNRESOLVED"]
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
    }


def dumps(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def render_markdown(r):
    t = r["totals"]
    out = [
        "# v0.90 blocker remainder (A027)", "",
        f"Classification: `{r['classification']}`. Summary of existing diagnostics: it resolves nothing and "
        f"authorizes no execution. Primary blocker `{r['primary_blocker']}` stays **{r['primary_blocker_status']}**.",
        "",
        f"{t['matrix_instances']} contributor source sites: {t['resolved_active']} resolved active, "
        f"{t['resolved_inactive']} resolved inactive, **{t['unresolved']} unresolved**. "
        f"{t['v3_unresolved_fields']} v3 root fields unresolved.",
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
    out += ["", "## Unresolved v3 root fields", "", "| Field | Why | Next evidence |", "|---|---|---|"]
    for name, f in r["v3_fields"].items():
        out.append(f"| `{name}` | {f['reason']} | {f['next_evidence']} |")
    dlc, lead = r["bounds"]["dlc"], r["bounds"]["country_leader"]
    out += ["", "## What is already bounded", "",
            f"- DLC: {dlc['gated_instance_count']} sites reference `has_dlc` "
            f"({dlc['gated_by_matrix_category']}); {dlc['unanchored_instance_count']} sites could not be "
            f"anchored by the scan. {dlc['limit']}",
            f"- Active leader: `{lead['bound_status']}`; {lead['matrix_instances_on_a_serialized_leader_trait']} "
            f"matrix sites sit on a serialized leader trait. {lead['premise']} {lead['scope']}", ""]
    return "\n".join(out)
