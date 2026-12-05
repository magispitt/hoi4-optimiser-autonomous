"""Focused regressions for the PLANNING_APPROXIMATION focus route planner (real pinned zip)."""
import re
import math
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.focus_index import open_pinned, build_index
from tools.approx.clausewitz import read_member
from tools.approx.focus_path import (RouteError, focus_days, main, plan_route, route_report, search_focus_speed_modifiers,
                                     select_tree, tree_universe)


@pytest.fixture(scope="module")
def index():
    with open_pinned() as zf:
        return build_index(zf)


def _f(fid, days=70, pre=(), mex=()):
    t = lambda v: {"value": v, "status": "SOURCE_DERIVED"}
    return {"id": fid, "kind": "focus", "file": "synthetic.txt", "line": 1,
            "base_days": t(days), "prerequisite_groups": t([list(g) for g in pre]),
            "mutually_exclusive": t(list(mex)), "has_available": t(False),
            "has_bypass": t(False), "has_allow_branch": t(False)}


def test_known_prerequisite_chain_reproduced(index):
    r = route_report(index, "ROM", "ROM_join_comintern")
    assert r["classification"] == "PLANNING_APPROXIMATION" and r["exactness_evidence"] is False
    assert r["status"] == "ROUTE"
    assert r["tree"]["value"] == "romanian_focus" and r["tree"]["status"] == "SOURCE_DERIVED"
    assert [s["id"] for s in r["steps"]] == [
        "ROM_preserve_greater_romania", "ROM_a_deal_with_the_devil",
        "ROM_basing_rights_for_soviet_union", "ROM_join_comintern"]
    assert [s["cumulative_days"]["value"] for s in r["steps"]] == [70, 140, 210, 280]
    assert r["total_days"] == {"value": 280, "status": "APPROXIMATED", "note": r["total_days"]["note"]}
    assert "focus-speed modifiers not applied" in r["total_days"]["note"]
    assert "ROM_balkans_dominance" in r["locked_out"]["value"]


def test_route_conditions_listed_unresolved(index):
    r = route_report(index, "ROM", "ROM_join_comintern")
    c = r["steps"][0]["conditions_unresolved"]
    assert c["status"] == "UNRESOLVED" and "available" in c["value"]


def test_or_choice_recorded_with_alternatives(index):
    r = route_report(index, "SOV", "SOV_leader_of_the_party_and_the_people")
    assert r["status"] == "ROUTE"
    choice = next(c for c in r["or_choices"]["value"] if c["focus"] == "SOV_leader_of_the_party_and_the_people")
    assert set(choice["group"]) == {"SOV_inheritor_of_the_mantle_of_lenin", "SOV_the_faithful_servant_of_lenin"}
    assert choice["chosen"] in choice["group"]
    assert len(choice["alternatives"]) == 2
    assert r["or_choices"]["status"] == "APPROXIMATED"
    ids = {s["id"] for s in r["steps"]}
    other = (set(choice["group"]) - {choice["chosen"]}).pop()
    assert other not in ids


def test_exclusion_search_avoids_mutually_exclusive_branch(index):
    r = route_report(index, "GER", "GER_the_proud_eagle_and_the_resurgent_dragon")
    assert r["status"] == "ROUTE"
    assert r["mutually_exclusive_pairs_in_route"]["value"] == []
    ids = {s["id"] for s in r["steps"]}
    assert "GER_ally_chiang_kai_shek" in ids and "GER_befriend_japan" not in ids


def test_mutually_exclusive_lockout_synthetic():
    u = {"a": _f("a", mex=["b"]), "b": _f("b", mex=["a"]), "c": _f("c", pre=[["a"]])}
    r = plan_route(u, "c")
    assert r["status"] == "ROUTE" and r["locked_out"]["value"] == ["b"]


def test_infeasible_when_closure_holds_exclusive_pair():
    u = {"a": _f("a", mex=["b"]), "b": _f("b"), "t": _f("t", pre=[["a"], ["b"]])}
    r = plan_route(u, "t")
    assert r["status"] == "INFEASIBLE"
    assert r["mutually_exclusive_pairs_in_route"]["value"] == [["a", "b"]]


def test_or_group_prefers_cheaper_closure_and_source_order_ties():
    u = {"x": _f("x", days=70), "y": _f("y", days=35), "z": _f("z", days=35),
         "t": _f("t", pre=[["x", "y", "z"]])}
    r = plan_route(u, "t")
    assert [s["id"] for s in r["steps"]] == ["y", "t"]
    assert r["total_days"]["value"] == 105


def test_unknown_target_fails_closed(index):
    with pytest.raises(RouteError, match="UNKNOWN_TARGET"):
        route_report(index, "ROM", "ROM_not_a_focus")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--target", "ROM_not_a_focus"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_ambiguous_tree_fails_closed_until_tree_given(index):
    with pytest.raises(RouteError, match="AMBIGUOUS_TREE"):
        select_tree(index, "FRA")
    t, basis = select_tree(index, "FRA", "french_focus")
    assert t["id"] == "french_focus" and basis == "LEXICAL_TAG_MATCH"


def test_shared_focus_attached_to_tree(index):
    t, _ = select_tree(index, "ENG")
    u = tree_universe(index, t)
    assert any(f["kind"] != "focus" for f in u.values())


def test_cli_text(index):
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "rom", "--target", "ROM_join_comintern"]) == 0
    out = buf.getvalue()
    assert out.startswith("[PLANNING_APPROXIMATION] ROM route to ROM_join_comintern")
    assert "total_days = 280" in out


# ---------------------------------------------------------------- X087: peace/war progress rates and modifier search

def test_no_war_totals_equal_base_days_and_war_defines_are_applied():
    with open_pinned() as zf:
        index = build_index(zf)
        search = search_focus_speed_modifiers(zf)
        defines = read_member(zf, "common/defines/00_defines.lua")
    rates = index["focus_progress"]["value"]
    for name in ("peace", "war"):  # re-read from source
        found = re.search(r"FOCUS_PROGRESS_%s\s*=\s*([0-9.]+)" % name.upper(), defines)
        assert rates[name] == float(found.group(1))
    plain = route_report(index, "ROM", "ROM_join_comintern")
    base = sum(s["base_days"]["value"] for s in plain["steps"])
    assert plain["total_days"]["value"] == base
    war = route_report(index, "ROM", "ROM_join_comintern", at_war_from="1936.3.1")
    # hand computation: 59 days of peace before 1936.3.1 (31 + 28), the rest at the war rate
    assert war["total_days"]["value"] == 59 + math.ceil((base - 59 * rates["peace"]) / rates["war"])
    assert war["progress"]["value"]["at_war_from"] == "1936.3.1"
    assert search["hits"] == [] and search["result"] == "NONE_FOUND" and search["files_scanned"] > 100
    with pytest.raises(RouteError):
        route_report(index, "ROM", "ROM_join_comintern", at_war_from="1936-03-01")


def test_focus_days_hand_cases_with_distinct_rates():
    assert focus_days(70, 0, 1, 1) == 70
    assert focus_days(70, 0, 1, 2) == 70                 # no war declared: war rate unused
    assert focus_days(70, 0, 1, 2, war_day=30) == 50     # 30 peace days + 40 progress at 2 per day
    assert focus_days(70, 100, 1, 2, war_day=30) == 35   # starts after the war began
    assert focus_days(70, 0, 1, 2, war_day=70) == 70     # finishes as the war starts
    assert focus_days(70, 0, 1, 0, war_day=10) is None
