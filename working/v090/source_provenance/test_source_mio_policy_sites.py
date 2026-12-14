"""A035 regressions: two sites re-derived by hand from the pinned files; ambiguity stays UNRESOLVED."""
import zipfile

import pytest

import source_mio_policy_sites as m
from source_mio_identity import parse

LAND = "common/military_industrial_organization/policies/_land_policies.txt"
SYNTH = m.POLICY_DIR + "p.txt"


@pytest.fixture(scope="module")
def report():
    return m.build_report(**m.load_inputs())


def test_committed_report_is_reproducible():
    assert m.main(["--check"]) == 0


def test_two_sites_equal_a_hand_reading_of_the_pinned_files(report):
    with zipfile.ZipFile(m.ZIP) as z:
        lines = z.read(LAND).decode("utf-8-sig").splitlines()
        trains = z.read("common/units/equipment/trains.txt").decode("utf-8-sig")
    # read by line number, not by the parser under test
    assert lines[53].strip() == "mio_policy_land_heavy_gantry_cranes = {"
    assert lines[68].strip() == "equipment_bonus = {"
    for line, scope in ((71, "heavy_tank_chassis"), (75, "train_equipment")):
        assert lines[line - 2].strip() == scope + " = {"
        assert lines[line - 1].strip() == "production_efficiency_cap_factor = 0.05"
        rows = [i for i in report["instances"] if i["line"] == line]
        assert len(rows) == 3
        for i in rows:
            assert (i["identity_status"], i["policy"], i["bonus_block"], i["equipment_scope"], i["value_raw"]) \
                == (m.MAPPED, "mio_policy_land_heavy_gantry_cranes", "equipment_bonus", scope, "0.05")
            assert i["trait"] is None and i["include_chain"] == []
    assert "train_equipment" in trains


def test_report_counts_and_line_bound(report):
    assert report["instance_count"] == 9 and report["distinct_source_sites"] == 3
    assert report["identity_status_counts"] == {m.MAPPED: 9}
    assert report["line_scope_counts"] == {m.NO_LINE: 3, m.NOT_NAMED: 6}
    crewe = next(i for i in report["instances"] if i["organization"] == "ENG_crewe_works_organization")
    assert [(r["line_id"], r["equipment_type"], r["archetype"]) for r in crewe["serialized_lines"]] \
        == [(11, "support_equipment_1", "support_equipment")]
    # nothing is promoted
    assert all(i["application_status"] == "UNRESOLVED" for i in report["instances"])
    assert all("PRODUCTION_STAT_WRITTEN_UNDER_EQUIPMENT_BONUS" in i["application_reasons"]
               for i in report["instances"])
    assert report["authoritative_modifier_ledger"] is None
    assert report["factory_efficiency_execution_authorized"] is False


GOOD = "pol = { equipment_bonus = { tank = {\nproduction_efficiency_cap_factor = 1 } } }"


def site(text, line=2, counts=None, catalogue=None, path=SYNTH, policy="pol"):
    return m.map_site(parse(text), line, policy, path, counts or {"pol": 1},
                      {"pol": SYNTH} if catalogue is None else catalogue)


@pytest.mark.parametrize("result,reason", [
    (site(GOOD, counts={"pol": 2}), "POLICY_NAME_NOT_UNIQUE"),
    (site(GOOD, catalogue={}), "CATALOGUE_DOES_NOT_LIST_THE_SAME_POLICY"),
    (site(GOOD, line=1), "NOT_EXACTLY_ONE_EFFICIENCY_ASSIGNMENT_ON_LINE"),
    (site(GOOD, policy="other"), "POLICY_DIFFERS_FROM_MATRIX_ROW"),
    (site(GOOD, path="common/military_industrial_organization/organizations/o.txt"),
     "SITE_NOT_IN_A_POLICY_FILE"),
    (site(GOOD.replace("pol = {", "pol = { include = x")), "POLICY_HAS_INCLUDE_OR_OVERRIDE_STRUCTURE"),
    (site("pol = { equipment_bonus = {\nproduction_efficiency_cap_factor = 1 } }"),
     "BRACE_PATH_IS_NOT_POLICY_BONUS_BLOCK_SCOPE"),
])
def test_ambiguous_site_stays_unresolved(result, reason):
    assert result == {"identity_status": "UNRESOLVED", "identity_reason": reason}


def test_line_scope_never_reads_unknown_as_not_named():
    archetypes = {"tank": "tank", "tank_1": "tank", "gun": "gun"}
    assert m.line_scope("tank", {1: "tank_1"}, archetypes)[0] == m.NAMED
    assert m.line_scope("tank", {1: "gun"}, archetypes)[0] == m.NOT_NAMED
    assert m.line_scope("tank", {1: "gun", 2: None}, archetypes)[0] == m.UNKNOWN
    assert m.line_scope("not_an_equipment", {1: "gun"}, archetypes)[0] == m.UNKNOWN
    assert m.line_scope("tank", {}, archetypes)[0] == m.NO_LINE
