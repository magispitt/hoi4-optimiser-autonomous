"""A012 regressions. All fixtures are SYNTHETIC diagnostics; the real
pipeline output is exercised by the source-contract-v2 workflow step."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_contributor_coverage_matrix import (ACTIVE, CLASSIFICATION, DOMAIN_OWNERS, INACTIVE, UNRESOLVED,
                                                build_coverage_matrix)

HERE = Path(__file__).resolve().parent
MAX, GAIN, START = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                    "production_factory_start_efficiency_factor")
SNAP = "snap"


def row(domain, name, keys=(MAX,), line=1):
    return {"path": domain + "/x.txt", "source_domain": domain, "file_sha256": "h",
            "brace_path": [{"name": name, "opening_line": line}], "site_indices": [0],
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


ROWS = [row("common/ideas", "idea_a", (MAX, GAIN)), row("common/ideas", "idea_b", line=5),
        row("common/technologies", "tech_a", (START,)), row("common/technologies", "tech_b", line=9),
        row("common/dynamic_modifiers", "dm"), row("common/bop", "bop"),
        row("common/decisions", "dec"), row("common/country_leader", "trait"),
        row("common/national_focus", "focus_done", (START,)), row("common/national_focus", "focus_other", (START,), 7),
        row("common/modifiers", "static_mod", (GAIN,))]
STATUS = {"idea_a": "ACTIVE_EXACT_ID_MATCH", "idea_b": "INACTIVE_EXACT_ID_ABSENT",
          "tech_a": "COMPLETED_EXACT_ID_MATCH", "tech_b": "NOT_COMPLETED_EXACT_ID_ABSENT",
          "dm": "NOT_APPLIED_EXACT_COUNTRY_AND_STATE_ABSENCE", "bop": "NOT_ACTIVE_FOR_ENG_EXACT_BOP_ABSENCE",
          "focus_done": "COMPLETED_EXACT_ID_MATCH", "focus_other": "UNRESOLVED",
          "static_mod": "NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS",
          "dec": "SERIALIZED_EXACT_ID_MATCH", "trait": "APPOINTED_ADVISOR_TRAIT_MATCH"}


def roles():
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS", "source_sha256": "src",
            "rows": copy.deepcopy(ROWS), "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}


def fail_closed(classification, **kw):
    return dict({"classification": classification, "snapshot_sha256": SNAP, "source_sha256": "src",
                 "source_applicability_proven": False, "factory_efficiency_execution_authorized": False,
                 "authoritative_modifier_ledger": None}, **kw)


def diags():
    out = {}
    for domain, (name, cls, field, _) in DOMAIN_OWNERS.items():
        rows = [dict(copy.deepcopy(r), **{field: STATUS[r["brace_path"][0]["name"]]})
                for r in ROWS if r["source_domain"] == domain]
        out[name] = fail_closed(cls, rows=rows)
    out["mio_identity"] = fail_closed("NON_AUTHORITATIVE_MIO_IDENTITY_JOIN", instances=[
        {"identity_status": "UNLOCKED_TRAIT_EXACT_MATCH", "identity_reason": "EXACT", "kind": "trait",
         "token": "t", "keys": ["production_efficiency_gain_factor"], "numeric_save_id": 41, "line_ids": [9],
         "source_path": "common/military_industrial_organization/organizations/g.txt", "source_line": 3,
         "source_organization_identity": "ENG_org"},
        {"identity_status": "UNRESOLVED", "identity_reason": "SELECTED_POLICY_SERIALIZATION_ABSENT",
         "kind": "policy", "token": "p", "keys": ["production_efficiency_cap_factor"], "numeric_save_id": 41,
         "line_ids": [9], "source_path": "common/military_industrial_organization/policies/p.txt",
         "source_line": 1, "source_organization_identity": "ENG_org"}])
    return out


def by_name(out):
    return {i["brace_path"][0] if i["family"] != "mio_line_scoped" else i["brace_path"][2]: i
            for i in out["instances"]}


def test_whitelisted_categories_and_fail_closed_flags():
    r, d = roles(), diags()
    orig = (copy.deepcopy(r), copy.deepcopy(d))
    out = build_coverage_matrix(r, d, SNAP)
    assert (r, d) == orig
    assert out["classification"] == CLASSIFICATION
    b = by_name(out)
    assert b["idea_a"]["category"] == ACTIVE and b["tech_a"]["category"] == ACTIVE
    assert {b[n]["category"] for n in ("idea_b", "tech_b", "dm", "bop")} == {INACTIVE}
    # identity matches without resolved timing/activation are not promoted
    assert b["dec"]["category"] == UNRESOLVED and b["trait"]["category"] == UNRESOLVED
    assert b["t"]["category"] == UNRESOLVED and b["t"]["category_reason"] == "IDENTITY_MATCH_ACTIVATION_UNRESOLVED"
    assert b["p"]["category"] == UNRESOLVED
    assert b["static_mod"]["category"] == INACTIVE
    assert out["domains_without_diagnostic"] == []
    assert b["focus_done"]["category"] == ACTIVE and b["focus_other"]["category"] == UNRESOLVED
    assert out["category_counts"] == {ACTIVE: 3, INACTIVE: 5, UNRESOLVED: 5}
    assert all(i["applicability"] == "UNRESOLVED" for i in out["instances"])
    assert out["all_required_contributors_resolved"] is False
    assert out["real_root_factory_efficiency_execution"] == "FAIL_CLOSED"
    assert out["applicability_resolved"] is False
    assert out["authoritative_modifier_ledger"] is None
    assert out["factory_efficiency_execution_authorized"] is False


def test_component_matrix_counts_each_component():
    m = build_coverage_matrix(roles(), diags(), SNAP)["component_matrix"]
    assert m["cap"]["country_modifier_container"] == {ACTIVE: 1, INACTIVE: 4, UNRESOLVED: 2}
    assert m["gain"]["country_modifier_container"] == {ACTIVE: 1, INACTIVE: 1, UNRESOLVED: 0}
    assert m["start"]["country_modifier_container"] == {ACTIVE: 2, INACTIVE: 0, UNRESOLVED: 1}
    assert m["gain"]["mio_line_scoped"][UNRESOLVED] == 1 and m["cap"]["mio_line_scoped"][UNRESOLVED] == 1


def test_unknown_status_and_missing_row_stay_unresolved():
    d = diags()
    d["idea_save_activation"]["rows"][0]["activation_status"] = "SOMETHING_NEW"
    d["technology_save_completion"]["rows"].pop()
    b = by_name(build_coverage_matrix(roles(), d, SNAP))
    assert b["idea_a"]["category"] == UNRESOLVED
    assert b["tech_b"]["category"] == UNRESOLVED
    assert b["tech_b"]["category_reason"] == "CONTAINER_MISSING_FROM_DIAGNOSTIC"


def test_unknown_domain_still_reports_no_diagnostic():
    r = roles()
    r["rows"].append(row("common/other_domain", "x"))
    out = build_coverage_matrix(r, diags(), SNAP)
    assert out["domains_without_diagnostic"] == ["common/other_domain"]


def test_all_resolved_still_never_authorizes():
    r = roles()
    r["rows"] = [x for x in r["rows"] if x["source_domain"] in ("common/ideas", "common/technologies")]
    d = diags()
    d["mio_identity"]["instances"] = []
    out = build_coverage_matrix(r, d, SNAP)
    assert out["all_required_contributors_resolved"] is True
    assert out["real_root_factory_efficiency_execution"] == "FAIL_CLOSED"
    assert out["authoritative_modifier_ledger"] is None


@pytest.mark.parametrize("change", ["missing", "classification", "promoted", "ledger", "snapshot", "source",
                                    "dup_rows", "mio_missing", "mio_snapshot", "roles_cls", "roles_promoted",
                                    "dup_roles", "no_snapshot"])
def test_rejects_inconsistent_or_promoted_inputs(change):
    r, d, snap = roles(), diags(), SNAP
    idea = d["idea_save_activation"]
    if change == "missing": del d["bop_presence"]
    elif change == "classification": idea["classification"] = "AUTHORITATIVE"
    elif change == "promoted": idea["source_applicability_proven"] = True
    elif change == "ledger": idea["authoritative_modifier_ledger"] = {}
    elif change == "snapshot": idea["snapshot_sha256"] = "other"
    elif change == "source": idea["source_sha256"] = "other"
    elif change == "dup_rows": idea["rows"].append(copy.deepcopy(idea["rows"][0]))
    elif change == "mio_missing": del d["mio_identity"]
    elif change == "mio_snapshot": d["mio_identity"]["snapshot_sha256"] = "other"
    elif change == "roles_cls": r["classification"] = "X"
    elif change == "roles_promoted": r["factory_efficiency_execution_authorized"] = True
    elif change == "dup_roles": r["rows"].append(copy.deepcopy(r["rows"][0]))
    elif change == "no_snapshot": snap = None
    with pytest.raises(ValueError):
        build_coverage_matrix(r, d, snap)


def test_deterministic_cli(tmp_path):
    from source_contributor_coverage_matrix_cli import NAMES
    paths = []
    rp, sp, op = tmp_path / "roles.json", tmp_path / "snap.json", tmp_path / "out.json"
    rp.write_text(json.dumps(roles())); sp.write_text(json.dumps({"canonical_snapshot_sha256": SNAP}))
    d = diags()
    for n in NAMES:
        p = tmp_path / (n + ".json"); p.write_text(json.dumps(d[n])); paths.append(str(p))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_contributor_coverage_matrix_cli.py"), str(rp), str(sp),
                        *paths, str(op)], check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    assert json.loads(texts[0]) == build_coverage_matrix(roles(), diags(), SNAP)
