"""Acceptance of the Land Combat Laboratory on directive scenarios 1-5 (L01d; scenario 6 in test_land_lab_tank_designs.py, PLANNING_APPROXIMATION).

The laboratory passes when each scenario runs from its file and is evaluated and reported as documented; no design
is required to win.
"""
import copy

import pytest

from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned

REPORTS = ll.HERE.parents[1] / "docs" / "land_lab_examples"
ROWS = {"directive_1_equal_ic": 5, "directive_2_terrain_and_role": 30, "directive_3_extra_artillery": 5,
        "directive_4_entrenchment": 8, "directive_5_divisions_needed": 9, "directive_6_tank_designs": 8}


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), lb.de._land()


@pytest.mark.parametrize("name,rows", ROWS.items())
def test_each_scenario_expands_and_has_a_committed_report(name, rows):
    batch, base = lb.load_batch(name)
    expanded = lb.expand(batch, base)
    assert len(expanded) == rows
    text = (REPORTS / f"{name}.md").read_text(encoding="utf-8")
    assert batch["name"] in text and "not exactness evidence" in text and "## Not modelled" in text
    assert f"{rows} rows (0 failed)" in text
    for row in expanded:
        assert f"| {row['label']} |" in text


def test_report_states_assumptions_and_limitations():
    text = (REPORTS / "README.md").read_text(encoding="utf-8")
    assert "## Assumptions" in text and "## Limitations" in text
    assert all(name in text for name in ROWS)


def test_equal_ic_report_is_reproduced_from_its_file(env):
    batch, base = lb.load_batch("directive_1_equal_ic")
    rep = lb.build_batch_report(batch, base, env=env)
    committed = (REPORTS / "directive_1_equal_ic.md").read_text(encoding="utf-8")
    header, body = lb._table(rep)
    for cells in body:
        assert "| " + " | ".join(cells) + " |" in committed


@pytest.mark.parametrize("name", ["directive_2_terrain_and_role", "directive_3_extra_artillery",
                                  "directive_4_entrenchment"])
def test_other_scenarios_run_from_their_files(env, name):
    """First and last row only, with few runs: routine CI checks evaluation, not the committed numbers."""
    batch, base = lb.load_batch(name)
    rows = lb.expand(batch, base)
    cache = ll.Cache()
    for row in (rows[0], rows[-1]):
        row["scenario"]["engine"]["runs"] = 2
        out = lb.run_row(row, *env, cache)
        assert out["status"] == "OK", out.get("error")
        assert out["mine_replacement_ic"] > 0 and out["mine_divisions"] >= 1


def test_divisions_needed_search_runs_and_reports(env):
    batch, base = lb.load_batch("directive_5_divisions_needed")
    batch = copy.deepcopy(batch)
    batch["grid"] = {"sides.mine.groups.0.template": batch["grid"]["sides.mine.groups.0.template"][1:2],
                     "battle.attack_directions": [1, 5]}
    batch["base"]["engine"]["runs"] = 6
    batch["search"]["high"] = 24
    rep = lb.build_batch_report(batch, base, env=env)
    narrow, wide = rep["rows"]
    assert narrow["required_quantity"] is None and narrow["mine_divisions"] == 24
    n = wide["required_quantity"]
    assert n is not None and wide["mine_divisions"] == n
    points = {p["quantity"]: p["mine_victory_probability"] for p in wide["search_evaluations"]}
    assert points[n] >= 0.5 and points[n - 1] < 0.5
    text = lb.render_text(rep)
    assert "required" in text and "not reached up to 24" in text


@pytest.mark.parametrize("threshold_at,low,high,expected", [(13, 1, 48, 13), (1, 1, 48, 1), (48, 1, 48, 48),
                                                            (99, 1, 48, None), (5, 5, 5, 5)])
def test_bisection_finds_the_smallest_winning_size(monkeypatch, threshold_at, low, high, expected):
    monkeypatch.setattr(lb, "summarise", lambda n: {"mine_victory_probability": float(n >= threshold_at),
                                                    "probability_intervals": None})
    calls = []
    found, (at, _), points = lb.bisect_quantity({"low": low, "high": high, "at_least": 0.5},
                                                lambda n: calls.append(n) or n)
    assert found == expected and at == (high if expected is None else expected)
    assert len(calls) == len(set(calls)) == len(points) <= 8


@pytest.mark.parametrize("change,match", [
    (lambda b: b["base"].__setitem__("sizing", {"mode": "equal_ic", "reference_side": "enemy"}), "explicit"),
    (lambda b: b["base"]["engine"].__setitem__("engine", "expected"), "stochastic"),
    (lambda b: b["search"].__setitem__("input", "sides.enemy.modifiers.entrenchment"), "quantity"),
    (lambda b: b["search"].__setitem__("at_least", 0), "at_least"),
    (lambda b: b["search"].__setitem__("low", 60), "search.high"),
    (lambda b: b.__setitem__("sensitivity", {"input": "battle.fort_level", "values": [0, 1]}), "not both"),
])
def test_search_rejects_unsupported_input(change, match):
    batch, base = lb.load_batch("directive_5_divisions_needed")
    batch = copy.deepcopy(batch)
    change(batch)
    with pytest.raises(ll.LandLabError, match=match):
        lb.expand(batch, base)
