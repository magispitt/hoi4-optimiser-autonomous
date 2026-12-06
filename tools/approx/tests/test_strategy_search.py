"""Regressions for the bounded strategy search (X079, PLANNING_APPROXIMATION). Not exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import branch_compare as bc
from tools.approx import strategy_search as ss
from tools.approx.clausewitz import open_pinned

WAR = "1938.1.1"
A, B = "branch:communism", "branch:neutrality"
ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "engine_tech_1", "armor_tech_1"]
SMALL = dict(top=1, tank_roles=["light"], tank_limit=10, division_limit=30, air_limit=50, ship_limit=20,
             max_hulls=1, assume=ASSUME)
CLI_SMALL = ["--top", "1", "--tank-roles", "light", "--tank-limit", "10", "--division-limit", "30", "--air-limit",
             "50", "--ship-limit", "20", "--max-hulls", "1", "--assume-technologies", *ASSUME]
ARTY = {"artillery_equipment_1": 1}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def one(zf):
    return ss.build_report(zf, "ROM", [A], [WAR], **SMALL)


@pytest.fixture(scope="module")
def pair(zf):
    return ss.build_report(zf, "ROM", [A, B], [WAR], {"arty": ARTY}, **SMALL)


def _dump(x):
    return json.dumps(x, sort_keys=True, default=str)


def test_one_candidate_search_equals_the_direct_run(zf, one):
    assert one["bound"]["candidates"] == 1 and one["status"] == "RANKED" and one["evaluated"] == 1
    direct = bc._side(zf, "ROM", A, WAR, dict(SMALL), None)
    assert _dump(one["top"][0]["result"]) == _dump(direct)
    assert one["top"][0]["score"] == direct["objective_score"]["value"]
    assert one["classification"] == "PLANNING_APPROXIMATION" and one["exactness_evidence"] is False
    assert all(v["trust_status"] for v in one["top"][0]["result"]["stages"].values())


def test_allocation_candidate_equals_the_direct_run_with_that_allocation(zf, pair):
    row = next(c for c in pair["top"] if c["split"] == "arty" and c["goal"] == A)
    direct = bc._side(zf, "ROM", A, WAR, dict(SMALL, allocation=ARTY), None)
    assert _dump(row["result"]) == _dump(direct)


def test_top_candidate_is_no_worse_than_every_evaluated_candidate(pair):
    assert pair["bound"]["candidates"] == 4 == pair["evaluated"]
    scores = [r["score"]["value"] for r in pair["table"]]
    assert scores and scores == sorted(scores, reverse=True)
    assert pair["top"][0]["score"] == max(scores)
    assert [r["rank"] for r in pair["table"]] == [1, 2, 3, 4]
    assert len(pair["top"]) == min(pair["top_k"], 4)


def test_order_is_deterministic_under_input_permutation(zf, pair):
    rev = ss.build_report(zf, "ROM", [B, A], [WAR], **SMALL)
    searched = [r for r in pair["table"] if r["split"] == ss.SEARCHED]
    assert _dump(rev["table"]) == _dump([dict(r, rank=i) for i, r in enumerate(searched, 1)])


def test_rank_ties_break_by_date_then_goal_then_split():
    cands = [{"goal": g, "war_date": d, "split": s, "score": v} for g, d, s, v in (
        ("b", "1939.1.1", "searched", 5.0), ("a", "1939.1.1", "x", 5.0), ("a", "1938.1.1", "searched", 5.0),
        ("a", "1939.1.1", "searched", 5.0), ("z", "1936.6.1", "searched", None), ("c", "1940.1.1", "searched", 9.0))]
    expect = [(c["goal"], c["war_date"], c["split"]) for c in ss.rank(cands)]
    assert expect == [("c", "1940.1.1", "searched"), ("a", "1938.1.1", "searched"), ("a", "1939.1.1", "searched"),
                      ("a", "1939.1.1", "x"), ("b", "1939.1.1", "searched"), ("z", "1936.6.1", "searched")]
    for perm in (cands[::-1], cands[2:] + cands[:2]):
        assert [(c["goal"], c["war_date"], c["split"]) for c in ss.rank(perm)] == expect


def test_bound_exceeded_exits_2_with_the_candidate_count_before_any_evaluation():
    out = io.StringIO()
    with redirect_stdout(out):
        code = ss.main(["--tag", "ROM", "--branches", A, B, "--war-dates", "1938.1.1,1939.1.1,1940.1.1",
                        "--max-candidates", "5"])
    rep = json.loads(out.getvalue())
    assert code == 2 and rep["status"] == "FAILED_CLOSED" and rep["candidates"] == 6 and rep["limit"] == 5
    assert "6 candidates" in rep["error"]
    with pytest.raises(ss.BoundExceeded):
        ss.enumerate_candidates([A, B], ["1938.1.1"], ["searched", "x"], limit=3)
    with pytest.raises(ss.StrategySearchError):
        ss.enumerate_candidates([A], ["1938.1.1"], ["searched"], limit=ss.HARD_MAX_CANDIDATES + 1)


def test_bad_input_exits_2():
    for argv in (["--tag", "ROM", "--war-dates", WAR],                                  # no goals
                 ["--tag", "ROM", "--branches", A, "--branches-from", "focus_branch", "--war-dates", WAR],
                 ["--tag", "ROM", "--branches", A],                                     # no dates
                 ["--tag", "ROM", "--branches", A, "--war-dates", WAR, "--enemy", "SOV"],
                 ["--tag", "ROM", "--branches", A, "--war-dates", "1938.13.1"],
                 ["--tag", "ROM", "--branches", A, "--war-dates", WAR, "--allocations", "[1]"],
                 ["--tag", "ROM", "--branches", A, "--war-dates", WAR, "--allocations", '{"searched": {"a": 1}}']):
        out = io.StringIO()
        with redirect_stdout(out):
            assert ss.main(argv) == 2, argv
        assert json.loads(out.getvalue())["status"] == "FAILED_CLOSED"
    assert ss.parse_dates("1939.1.1, 1938.1.1,1939.1.1") == ["1938.1.1", "1939.1.1"]


def test_unreachable_goal_is_listed_and_not_ranked(zf):
    rep = ss.build_report(zf, "ROM", ["ROM_no_such_focus"], [WAR], **SMALL)
    assert rep["status"] == "NO_CANDIDATE_EVALUATED" and rep["top"] == [] and rep["table"] == []
    assert rep["excluded_goals"][0]["goal"] == "ROM_no_such_focus" and rep["excluded_goals"][0]["reason"]


def test_date_not_after_the_start_fails_closed_and_is_not_scored(zf):
    rep = ss.build_report(zf, "ROM", [A], ["1936.1.1"], **SMALL)
    assert rep["status"] == "NO_CANDIDATE_EVALUATED" and rep["table"] == []
    assert len(rep["failed_closed"]) == 1 and "must be after" in rep["failed_closed"][0]["error"]


def test_sources_from_focus_branch_and_conflict_dates(zf):
    goals = ss.branches_from_focus_branch(zf, "ROM")
    assert goals and all(g.startswith("branch:") for g in goals) and goals == sorted(set(goals))
    dates = ss.dates_from_conflict_dates(zf, "ROM")
    assert dates and dates == ss.parse_dates(dates)


def test_cli_json_and_text_render(pair):
    for fmt in ("markdown", "text"):
        text = ss.render(pair, fmt)
        for word in ("Bound", "All evaluated candidates", "Top candidates", "Stage trust status", "Caveats",
                     "never the optimal playthrough", "PLANNING_APPROXIMATION"):
            assert word in text
    assert "4 candidates" in ss.render(pair, "text")


def test_cli_end_to_end_matches_build_report(one):
    out = io.StringIO()
    with redirect_stdout(out):
        code = ss.main(["--tag", "ROM", "--branches", A, "--war-dates", WAR, "--format", "json", *CLI_SMALL])
    rep = json.loads(out.getvalue())
    assert code == 0 and _dump(rep["top"][0]["result"]) == _dump(json.loads(json.dumps(one["top"][0]["result"],
                                                                                       default=str)))
