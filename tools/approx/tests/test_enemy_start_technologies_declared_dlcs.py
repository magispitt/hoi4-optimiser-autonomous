"""M014d regressions: the enemy side reads its start technologies under the same declared DLC set as the design stages.

Nothing here is a golden or exactness evidence. Counts come from the pinned game files through tech_at_date; the
undeclared-identity tests show that a run with no declared set is unchanged."""
import copy
import inspect

import pytest

from tools.approx import division_combat as dc
from tools.approx import enemy_force as ef
from tools.approx import force_for_date as ffd
from tools.approx import pipeline_propagation as pq
from tools.approx.clausewitz import open_pinned

DATE = "1939.9.1"
ALL_DLCS = ["No Step Back", "By Blood Alone", "Man the Guns"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def test_enemy_force_start_technologies_declared_exceed_undeclared_and_undeclared_is_unchanged(zf):
    undeclared = ef._ai_technologies(zf, "GER", DATE, (), (), "1936.1.1")
    same = ef._ai_technologies(zf, "GER", DATE, (), (), "1936.1.1", None)
    declared = ef._ai_technologies(zf, "GER", DATE, (), (), "1936.1.1", ALL_DLCS)
    assert undeclared == same and len(undeclared) == 14  # the measured undeclared count (M014 / M014c)
    assert set(undeclared) < set(declared) and len(declared) > len(undeclared)
    assert "basic_light_tank_chassis" in declared and "basic_light_tank_chassis" not in undeclared


def test_every_enemy_side_entry_point_takes_an_optional_declared_set_defaulting_to_none():
    for fn in (dc.enemy_opponents, ffd.ai_enemy_estimate, ffd.ai_enemy_opponents, ef._ai_technologies):
        assert inspect.signature(fn).parameters["start_dlcs"].default is None, fn
    assert inspect.signature(ef.build_report).parameters["start_dlcs"].default is None


def test_enemy_opponents_declared_reads_more_technologies_and_records_the_set(zf):
    from tools.approx.division_eval import _land
    land = _land()
    ops, info = dc.enemy_opponents(zf, "HUN", DATE, land=land, top=1)
    assert "enemy_start_declared_dlcs" not in info and "enemy_start_technologies" not in info  # undeclared: unchanged
    ops_d, info_d = dc.enemy_opponents(zf, "HUN", DATE, land=land, top=1, start_dlcs=ALL_DLCS)
    assert info_d["enemy_start_declared_dlcs"] == sorted(ALL_DLCS)
    assert info_d["enemy_start_technologies"] > 12  # HUN undeclared start read is 12 at the date (M014c measurement)
    assert info_d["source"] == info["source"]


def _stages(dlcs):
    return {"land": {"enabled_dlcs": dlcs}, "air": {"fighter": {"enabled_dlcs": dlcs}},
            "navy": {"destroyer": {"enabled_dlcs": dlcs}}}


def _report(enemy_node, dlcs=None):
    dlcs = dlcs or sorted(ALL_DLCS)
    return {**_stages(dlcs), "enemy_estimate": enemy_node}


def test_audit_reports_an_undeclared_enemy_read_and_never_reconciles_it():
    a = pq.enemy_start_technology_dlcs(_report({"enemy": "GER", "templates": []}))
    assert a["enemy_read_present"] and a["undeclared_reads"] == 1 and a["all_equal"] is False
    assert a["status"]["status"] == "UNRESOLVED"


def test_audit_reports_a_different_declared_set_and_accepts_the_same_one():
    other = pq.enemy_start_technology_dlcs(_report({"enemy_start_declared_dlcs": ["No Step Back"]}))
    assert other["all_equal"] is False and other["enemy_declared_dlc_sets"] == [["No Step Back"]]
    assert other["design_stage_dlc_sets"] == [sorted(ALL_DLCS)] and other["status"]["status"] == "UNRESOLVED"
    same = pq.enemy_start_technology_dlcs(_report({"enemy_start_declared_dlcs": list(ALL_DLCS)}))
    assert same["all_equal"] is True and "status" not in same


def test_audit_finds_enemy_force_estimate_infos_nested_in_the_land_stage():
    node = {"source": "enemy_force estimate: GER top land_force_design templates at 1939.9.1"}
    rep = {**_stages(sorted(ALL_DLCS)), "land": {"enabled_dlcs": sorted(ALL_DLCS), "division_templates": {
        "infantry": {"combat": {"opponents": copy.deepcopy(node)}}}}}
    a = pq.enemy_start_technology_dlcs(rep)
    assert a["enemy_read_present"] and a["undeclared_reads"] == 1 and not a["all_equal"]
    node["enemy_start_declared_dlcs"] = list(ALL_DLCS)
    rep["land"]["division_templates"]["infantry"]["combat"]["opponents"] = node
    assert pq.enemy_start_technology_dlcs(rep)["all_equal"] is True


def test_report_without_an_enemy_has_nothing_to_compare_and_is_no_divergence():
    a = pq.enemy_start_technology_dlcs(_stages(sorted(ALL_DLCS)))
    assert a == {"enemy_read_present": False, "all_equal": True}
