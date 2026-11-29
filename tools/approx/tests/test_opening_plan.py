"""End-to-end regressions for the PLANNING_APPROXIMATION opening-years plan (real pinned zip)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned
from tools.approx.construction_plan import parse_policy
from tools.approx.opening_plan import OpeningPlanError, build_opening_plan, main, render_markdown
from tools.approx.tech_schedule import date_to_day


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rom(zf):
    return build_opening_plan(zf, "ROM", "branch:communism", ["advanced_machine_tools"],
                              parse_policy("civ-first-until", "1937.1.1"))


def test_labelled_and_period(rom):
    assert rom["classification"] == "PLANNING_APPROXIMATION"
    assert rom["exactness_evidence"] is False
    assert rom["period"] == {"start": "1936.1.1", "end": "1938.12.31"}
    assert rom["simplifications"]["status"] == "APPROXIMATED"


def test_focus_dates_monotonic_and_contiguous(rom):
    steps = rom["focus"]["steps"]["value"]
    assert steps and steps[-1]["id"] == rom["focus"]["target"]
    assert steps[0]["start"] == "1936.1.1"
    for a, b in zip(steps, steps[1:]):
        assert a["complete"] == b["start"]
    days = [date_to_day(s["complete"]) for s in steps]
    assert days == sorted(days)
    assert date_to_day(steps[-1]["complete"]) - date_to_day("1936.1.1") == rom["focus"]["total_days"]["value"]


def test_research_dates_monotonic_per_dependency(rom):
    r = rom["research"]
    for bound in ("lower", "upper"):
        rows = r[bound]["rows"]
        assert rows[-1]["id"] == "advanced_machine_tools"
        for x in rows:
            assert date_to_day(x["start"]) <= date_to_day(x["complete"])
        ends = [date_to_day(x["complete"]) for x in rows]
        assert ends == sorted(ends)
    low = {x["id"]: date_to_day(x["complete"]) for x in r["lower"]["rows"]}
    up = {x["id"]: date_to_day(x["complete"]) for x in r["upper"]["rows"]}
    assert all(low[k] <= up[k] for k in low)


def test_construction_monthly_non_decreasing(rom):
    months = rom["construction"]["monthly"]["value"]
    assert len(months) == 36
    assert months[-1]["date"] == "1939.1.1"
    for a, b in zip(months, months[1:]):
        assert date_to_day(a["date"]) < date_to_day(b["date"])
        assert b["civilian_factories"] >= a["civilian_factories"]
        assert b["military_factories"] >= a["military_factories"]


def test_unresolved_aggregated_from_every_track(rom):
    tracks = {u["track"] for u in rom["unresolved"]}
    assert {"focus", "research", "construction", "interaction"} <= tracks
    assert all(u["status"] == "UNRESOLVED" for u in rom["unresolved"])


def test_markdown_sections_all_labelled(rom):
    md = render_markdown(rom)
    for heading in ("## Focus sequence", "## Research schedule", "## Factories by month"):
        line = next(x for x in md.splitlines() if x.startswith(heading))
        assert "PLANNING_APPROXIMATION" in line
    assert "## UNRESOLVED" in md and "## Simplifications" in md


def test_focus_id_goal_and_no_research(zf):
    rep = build_opening_plan(zf, "ROM", "ROM_join_comintern", [], parse_policy("mil-only"))
    assert rep["focus"]["target"] == "ROM_join_comintern"
    assert rep["research"] is None


@pytest.mark.parametrize("goal,targets", [("branch:no_such_ideology", []), ("NO_SUCH_FOCUS", []),
                                          ("ROM_join_comintern", ["no_such_tech"])])
def test_fail_closed(zf, goal, targets):
    with pytest.raises(OpeningPlanError):
        build_opening_plan(zf, "ROM", goal, targets, parse_policy("mil-only"))


def test_cli_json_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--goal", "branch:communism", "--format", "json"]) == 0
    assert json.loads(buf.getvalue())["classification"] == "PLANNING_APPROXIMATION"
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "XXX", "--goal", "branch:communism"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
