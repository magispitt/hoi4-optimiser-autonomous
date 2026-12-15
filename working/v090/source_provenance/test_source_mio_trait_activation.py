"""A038 regressions. Rule cases are SYNTHETIC; the committed-report tests read the pinned inputs read-only."""
import json
import re
import zipfile

import pytest

import source_mio_trait_activation as m
from source_mio_identity import parse

F = "common/military_industrial_organization/organizations/o.txt"
TEXT = """base_org = {
    equipment_type = { kit_a kit_b }
    trait = {
        token = t_plain
        production_bonus = { production_efficiency_gain_factor = 0.05 }
    }
    trait = {
        token = t_limited
        limit_to_equipment_type = { kit_a }
        production_bonus = { production_efficiency_gain_factor = 0.05 }
    }
    trait = {
        token = t_org
        organization_modifier = { production_efficiency_gain_factor = 0.05 }
    }
}
child_org = {
    include = base_org
}
over_org = {
    include = base_org
    override_trait = { token = t_plain }
}
del_org = {
    include = base_org
    delete_included_values = { trait }
}
"""
DOC = "\n".join(m.STATEMENTS.values())
ARCH = {"kit_a": "kit_a", "kit_b": "kit_b", "kit_b_1": "kit_b", "other": "other"}
LINES = {"t_plain": 3, "t_limited": 7, "t_org": 12}


def run(org, token, line_types, unlocked=None, doc=DOC, text=TEXT, at=None):
    tree = parse(text)
    orgs = {n: [{"path": F, "include": [v for k, v, _ in b if k == "include"]}] for n, b, _ in tree}
    site = {"brace_path": [org, "trait", token], "opening_lines": [at or LINES[token] + 1], "path": F, "numeric_save_id": 1,
            "modifier_keys": ["production_efficiency_gain_factor"]}
    return m.evaluate_site(site, {F: tree}, orgs, m.documentation_statements(doc), line_types,
                           [token] if unlocked is None else unlocked, ARCH)


def test_unlocked_trait_with_assigned_line_in_mio_scope_meets_the_source_rule():
    r = run("child_org", "t_plain", {5: "kit_b_1"})
    assert r["outcome"] == m.MET and r["equipment_scope_source"] == "equipment_type" and r["key_container"] == ["production_bonus"]
    assert r["defined_in"] == "base_org" and r["include_chain"] == ["child_org", "base_org"]


def test_trait_limit_narrows_the_scope():
    assert run("child_org", "t_limited", {5: "kit_a"})["outcome"] == m.MET
    r = run("child_org", "t_limited", {5: "kit_b_1"})
    assert r["outcome"] == m.OUTSIDE and r["equipment_scope"] == ["kit_a"]


def test_no_observed_assignment_stays_unresolved():
    r = run("child_org", "t_plain", {})
    assert r["outcome"] == m.UNRESOLVED and r["outcome_reason"] == "NO_ASSIGNMENT_OBSERVED_IN_PRETURN_SNAPSHOT"


def test_unknown_type_never_proves_outside():
    assert run("child_org", "t_plain", {5: "mystery"})["outcome"] == m.UNRESOLVED


def test_unlocking_alone_and_missing_token_are_not_enough():
    assert run("child_org", "t_plain", {5: "kit_a"}, unlocked=["x"])["outcome_reason"] == "TOKEN_NOT_IN_SERIALIZED_UNLOCKED_LIST"
    r = m.evaluate_site({"brace_path": ["child_org", "trait", "t_plain"], "opening_lines": [4], "path": F, "numeric_save_id": 1,
                         "modifier_keys": ["production_efficiency_gain_factor"]}, {}, {}, m.documentation_statements(DOC), {}, None, ARCH)
    assert r["outcome_reason"] == "MIO_INSTANCE_NOT_SERIALIZED"


def test_organization_modifier_container_is_a_different_rule():
    r = run("child_org", "t_org", {5: "kit_a"})
    assert r["outcome"] == m.UNRESOLVED and r["outcome_reason"] == "KEYS_NOT_EXCLUSIVELY_UNDER_PRODUCTION_BONUS"


@pytest.mark.parametrize("org,how", [("over_org", "OVERRIDE_TRAIT"), ("del_org", "DELETE_INCLUDED_VALUES")])
def test_including_organization_changes_leave_the_site_unresolved(org, how):
    r = run(org, "t_plain", {5: "kit_a"})
    assert r["outcome"] == m.UNRESOLVED and r["changed_by"] == {"organization": org, "how": how}


def test_missing_documentation_or_wrong_line_fails_closed():
    assert run("child_org", "t_plain", {5: "kit_a"}, doc="nothing")["outcome_reason"] == "DOCUMENTED_STATEMENT_NOT_FOUND"
    assert run("child_org", "t_plain", {5: "kit_a"}, at=99)["outcome_reason"] == "TRAIT_BLOCK_NOT_FOUND_AT_SITE_IN_INCLUDE_CHAIN"


# ---------------------------------------------------------------- committed report against the pinned files
@pytest.fixture(scope="module")
def report():
    return m.build_report(**m.load_inputs())


@pytest.fixture(scope="module")
def pinned():
    with zipfile.ZipFile(m.ZIP) as z:
        return {"org": z.read("common/military_industrial_organization/organizations/00_generic_organization.txt").decode("utf-8-sig").split("\n"),
                "doc": z.read(m.DOC).decode("utf-8-sig").split("\n")}


def test_committed_files_are_current_and_cover_the_eight_sites(report):
    assert m.OUT_JSON.read_text(encoding="utf-8") == m.dumps(report) and m.OUT_MD.read_text(encoding="utf-8") == m.markdown(report)
    assert report["site_count"] == 8 and report["rule_status"] == m.RULE_STATUS
    assert report["source_applicability_proven"] is False and report["authoritative_modifier_ledger"] is None
    assert sum(report["outcome_counts"].values()) == 8


def test_documented_rule_lines_are_where_the_report_says(report, pinned):
    for key, s in report["documentation"]["statements"].items():
        assert s["lines"], key
        for n in s["lines"]:
            assert s["text"] in " ".join(pinned["doc"][n - 1].lstrip("# \t").split())


def _site(report, org, token):
    return next(s for s in report["sites"] if s["organization"] == org and s["trait_token"] == token)


def test_site_rule_text_rederived_by_hand_assigned_line_in_scope(report, pinned):
    """ENG_rsaf_enfield mass_rifle_production: the pinned text puts the cap factor under production_bonus, no limit."""
    s = _site(report, "ENG_rsaf_enfield_organization", "generic_mio_trait_mass_rifle_production")
    block = "\n".join(pinned["org"][s["trait_block_line"] - 1:]).split("\n\t}\n")[0]  # the trait block, up to its closing brace
    assert "token = generic_mio_trait_mass_rifle_production" in block and "limit_to_equipment_type" not in block
    assert re.search(r"production_bonus = \{\s*production_efficiency_cap_factor = 0\.03", block)
    assert s["equipment_scope"] == ["infantry_equipment"] and s["equipment_scope_source"] == "equipment_type"
    assert s["serialized_lines"] == [{"line_id": 9, "equipment_type": "infantry_equipment_2", "archetype": "infantry_equipment", "result": "IN_SCOPE"}]
    assert s["outcome"] == m.MET


def test_site_rule_text_rederived_by_hand_trait_limit_unresolved_without_known_scope(report, pinned):
    """ENG_de_havilland narrow_build: limited to mio_cat_eq_all_medium_plane; that category is not a known archetype here, so UNRESOLVED."""
    s = _site(report, "ENG_de_havilland_organization", "generic_mio_trait_narrow_build")
    block = "\n".join(pinned["org"][s["trait_block_line"] - 1: s["trait_block_line"] + 14])
    assert "limit_to_equipment_type = { mio_cat_eq_all_medium_plane }" in block
    assert re.search(r"production_bonus = \{\s*production_efficiency_gain_factor = 0\.05", block)
    assert s["equipment_scope"] == ["mio_cat_eq_all_medium_plane"] and s["equipment_scope_source"] == "limit_to_equipment_type"
    assert s["outcome"] == m.UNRESOLVED and s["outcome_reason"] == "LINE_OR_SCOPE_TYPE_UNKNOWN"


def test_override_site_and_no_promotion(report):
    s = _site(report, "ENG_crewe_works_organization", "generic_mio_trait_joint_stock_scheme")
    assert s["outcome"] == m.UNRESOLVED and s["outcome_reason"] == "TRAIT_CHANGED_BY_INCLUDING_ORGANIZATION"
    matrix = json.loads(m.MATRIX.read_text(encoding="utf-8"))
    rows = [i for i in matrix["instances"] if i["category_reason"] == m.REASON]
    assert len(rows) == 8 and all(i["category"] == "UNRESOLVED" and i["applicability"] == "UNRESOLVED" for i in rows)
