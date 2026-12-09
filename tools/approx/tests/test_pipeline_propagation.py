"""M003 regressions: one force_for_date run passes the same inputs to every stage (PLANNING_APPROXIMATION).

The end-to-end tests inspect the JSON of real runs (ROM, 1939.9.1) with ``pipeline_propagation.audit``; the unit tests
use hand-built reports to show each divergence is detected and reported, never patched. Nothing here is a golden or
exactness evidence."""
import copy

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import pipeline_propagation as pq
from tools.approx.clausewitz import open_pinned

ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"]
KW = dict(assume=ASSUME, tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
          ship_limit=20, max_hulls=1)
WAR = "1939.9.1"
ALL_DLCS = ["No Step Back", "By Blood Alone", "Man the Guns"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def default_run(zf):
    return ffd.build_report(zf, "ROM", WAR, **KW)


@pytest.fixture(scope="module")
def declared_run(zf):
    return ffd.build_report(zf, "ROM", WAR, dlcs=ALL_DLCS, **KW)


def test_default_run_stages_agree_on_technologies_and_availability_but_not_dlc_sets(zf, default_run):
    a = pq.audit(zf, default_run)
    assert a["technologies"]["all_equal"] and a["technologies"]["schedule_count"] > 0
    assert a["technologies"]["user_asserted_count"] == len(ASSUME)
    assert a["equipment_availability"]["all_available_at_line_start"] and a["equipment_availability"]["lines"]
    assert a["dlc_sets"]["declared"] == {"air:fighter": ["By Blood Alone"], "land": ["No Step Back"],
                                         "navy:destroyer": ["Man the Guns"]}
    # each design tool keeps its own default: recorded, not hidden. M014: the start technologies were also read with no
    # declared set, which the audit now reports (the pre-M014 pin was ["dlc_sets"] only).
    assert a["divergences"] == ["dlc_sets", "start_technology_dlcs"]
    assert a["start_technology_dlcs"]["start_read_under_declared_dlcs"] is False
    assert a["start_technology_dlcs"]["status"]["status"] == "UNRESOLVED"
    assert a["dlc_sets"]["status"]["status"] == "UNRESOLVED"
    assert "declared_dlcs" not in default_run["parameters"]["value"]  # default reports are unchanged


def test_declared_dlc_set_reaches_every_design_stage_and_clears_the_divergence(zf, declared_run):
    a = pq.audit(zf, declared_run)
    assert declared_run["parameters"]["value"]["declared_dlcs"] == ALL_DLCS
    assert a["dlc_sets"]["single_declared_set"]
    assert all(v == sorted(ALL_DLCS) for v in a["dlc_sets"]["declared"].values()) and len(a["dlc_sets"]["declared"]) == 3
    assert a["divergences"] == []
    assert a["technologies"]["all_equal"]
    sd = a["start_technology_dlcs"]  # M014: the start technologies were read under the same declared set
    assert sd["start_read_under_declared_dlcs"] and sd["all_equal"] and sd["start_declared_dlcs"] == sorted(ALL_DLCS)
    assert declared_run["technologies"]["start_declared_dlcs"] == sorted(ALL_DLCS)


def test_production_equipment_not_produced_before_its_availability_date(zf, default_run):
    lines = pq.audit(zf, default_run)["equipment_availability"]["lines"]
    for ln in lines:
        assert ln["status"] == "AVAILABLE_AT_START", ln
        assert ln["unlocking_technologies"] and ln["first_available"] == default_run["start"]
        assert ln["units"] > 0


def test_stockpile_and_oob_are_not_counted_in_the_plain_report_and_say_so(zf, default_run):
    s = pq.audit(zf, default_run)["stockpile_and_oob"]
    assert s == {"production_counts_start_stockpile_times": 0, "start_stockpile_ignored_and_tagged": True}


def test_design_stage_technology_set_equals_schedule_set_plus_the_same_assertions(default_run):
    schedule = set(default_run["technologies"]["technologies"]["value"])
    land = default_run["land"]["technologies"]
    assert set(land["assumed"]["value"]) == schedule | set(ASSUME) and set(land["user_asserted"]["value"]) == set(ASSUME)
    for kind in ("air", "navy"):
        for a in default_run[kind].values():
            assert set(a["technologies"]["value"]) == schedule
            assert set(a["assumed_technologies"]["value"]) == set(ASSUME)


def test_technology_divergence_is_detected_and_reported(default_run):
    bad = copy.deepcopy(default_run)
    bad["land"]["technologies"]["assumed"]["value"].append("extra_tech")
    bad["navy"]["destroyer"]["technologies"]["value"].pop()
    bad["air"]["fighter"]["assumed_technologies"]["value"].pop()
    t = pq.tech_sets(bad)
    assert not t["all_equal"] and t["stages"]["land"]["only_in_stage"] == ["extra_tech"]
    assert len(t["stages"]["navy:destroyer"]["only_in_schedule"]) == 1
    assert t["stages"]["air:fighter"]["assertions_equal_to_land"] is False


def test_equipment_before_availability_is_detected_with_its_date(zf, default_run):
    bad = copy.deepcopy(default_run)
    tech = bad["production"]["lines"][0]
    unlock = {u["technology"] for u in pq.dt.unlock_index(zf)["equipment"][tech["equipment"]]}
    for t in unlock:
        bad["technologies"]["per_technology"][t] = {"status": "scheduled", "complete_lower": "1938.2.1",
                                                    "complete_upper": "1938.4.1"}
    a = pq.equipment_availability(zf, bad)
    row = next(r for r in a["lines"] if r["equipment"] == tech["equipment"])
    assert row["status"] == "PRODUCED_BEFORE_AVAILABILITY" and row["first_available"] == "1938.4.1"
    assert a["violations"] == [tech["equipment"]] and not a["all_available_at_line_start"]
    for t in unlock:
        del bad["technologies"]["per_technology"][t]
    assert pq.equipment_availability(zf, bad)["lines"][0]["status"] == "UNLOCK_TECHNOLOGY_NOT_HELD_ON_WAR_DATE"


def test_start_stockpile_counted_once_invariant():
    ok = {"equipment_limit": {"value": [{"archetype": "A", "produced_units": 10, "stockpile_units": 5,
                                         "units_available": 15}]}}
    assert pq.check_field(ok)["counted_once"] is True
    doubled = copy.deepcopy(ok)
    doubled["equipment_limit"]["value"][0]["units_available"] = 20  # stockpile added a second time
    r = pq.check_field(doubled)
    assert r["counted_once"] is False and r["mismatched"] == ["A"]


def test_start_technology_dlc_divergence_is_detected_and_not_reconciled(declared_run):
    bad = copy.deepcopy(declared_run)
    bad["technologies"]["start_declared_dlcs"] = ["No Step Back"]
    sd = pq.start_technology_dlcs(bad)
    assert not sd["all_equal"] and sd["status"]["status"] == "UNRESOLVED"
    assert sd["stages"]["land"]["equal_to_start_read"] is False
    assert sd["start_declared_dlcs"] == ["No Step Back"]  # reported with both sets, never patched
