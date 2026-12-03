"""Focused regressions for source-resolved research-speed bonuses (X012, PLANNING_APPROXIMATION)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_index import build_index
from tools.approx.tech_path import main
from tools.approx.tech_schedule import ScheduleError, resolve_research_speed, schedule


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


def _idea_value(text, idea, key):
    m = re.search(r"\n\s*" + re.escape(idea) + r"\s*=\s*\{", text)
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    body = re.sub(r"#[^\n]*", "", text[m.end():i])
    return float(re.search(r"\b" + key + r"\s*=\s*(-?[\d.]+)", body).group(1))


def test_start_idea_research_speed_reread_from_source(zf, index):
    v = _idea_value(read_member(zf, "common/ideas/_economic.txt"), "free_trade", "research_speed_factor")
    r = resolve_research_speed(zf, index, [("free_trade", "SOURCE_DERIVED")])
    assert r["multiplier"]["value"] == pytest.approx(1 + v)
    assert r["multiplier"]["status"] == "APPROXIMATED"
    (c,) = r["contributions"]
    assert c["value"] == v and c["status"] == "SOURCE_DERIVED" and "free_trade" in c["note"]


def test_ahead_of_time_and_min_speed_defines_reread(zf, index):
    text = read_member(zf, "common/defines/00_defines.lua")
    f = float(re.search(r"BASE_YEAR_AHEAD_PENALTY_FACTOR\s*=\s*([0-9.]+)", text).group(1))
    mn = float(re.search(r"MIN_RESEARCH_SPEED\s*=\s*([0-9.]+)", text).group(1))
    assert index["defines"]["BASE_YEAR_AHEAD_PENALTY_FACTOR"]["value"] == f
    assert index["defines"]["MIN_RESEARCH_SPEED"]["value"] == mn
    r = resolve_research_speed(zf, index, [], user_bonus=-5)   # floored, never zero or negative
    assert r["multiplier"]["value"] == pytest.approx(mn)


def test_hand_computed_one_tech(index):
    t = index["technologies"]["basic_machine_tools"]
    base = t["base_days"]["value"]
    assert base == t["research_cost"]["value"] * index["defines"]["BASE_TECH_COST"]["value"]
    start = f"{t['start_year']['value']}.1.1"   # not ahead of time: both bounds equal
    speed = {"multiplier": {"value": 1.25, "status": "APPROXIMATED"}, "contributions": []}
    sc = schedule(index, ["basic_machine_tools"], [], 1, start, speed)
    for b in ("lower", "upper"):
        assert sc[b]["total_days"] == pytest.approx(base / 1.25)
        assert sc[b]["rows"][0]["base_days"] == base


def test_larger_bonus_never_lengthens_schedule(index):
    from tools.approx.tech_path import plan
    route = [r["id"] for r in plan(index, ["advanced_machine_tools"], [])["route"]]
    prev = None
    for m in (0.5, 1.0, 1.1, 1.5, 2.0):
        sc = schedule(index, route, [], 2, "1936.1.1", {"multiplier": {"value": m}, "contributions": []})
        tot = (sc["lower"]["total_days"], sc["upper"]["total_days"])
        if prev:
            assert tot[0] <= prev[0] + 1e-6 and tot[1] <= prev[1] + 1e-6
        prev = tot


def test_unresolved_bonuses_listed(index):
    sc = schedule(index, ["basic_machine_tools"], [], 1, "1936.1.1")
    assert sc["research_speed"]["value"] == 1.0
    assert sc["research_speed_bonuses"]["status"] == "UNRESOLVED"
    assert any("add_tech_bonus" in x for x in sc["research_speed_bonuses"]["value"])


def test_cli_bonus_flag():
    out = {}
    for bonus in (None, "0.2"):
        args = ["--target", "advanced_machine_tools", "--tag", "ROM", "--start", "1936.1.1", "--format", "json"]
        if bonus:
            args += ["--research-speed-bonus", bonus]
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(args) == 0
        out[bonus] = json.loads(buf.getvalue())["schedule"]
    assert out["0.2"]["research_speed"]["value"] == pytest.approx(out[None]["research_speed"]["value"] + 0.2)
    assert out["0.2"]["lower"]["total_days"] <= out[None]["lower"]["total_days"]


def test_x061_granted_technology_speed_reread(zf, index):
    text = read_member(zf, "common/technologies/electronic_mechanical_engineering.txt")
    v = _idea_value(text, "mechanical_computing", "research_speed_factor")
    r = resolve_research_speed(zf, index, [], technologies=["mechanical_computing", "basic_machine_tools"])
    assert r["multiplier"]["value"] == pytest.approx(1 + v)
    (c,) = r["contributions"]
    assert c["value"] == v and c["status"] == "SOURCE_DERIVED" and "mechanical_computing" in c["note"]


def test_x061_route_technology_speeds_later_research_only(zf, index):
    route = ["electronic_mechanical_engineering", "mechanical_computing"]
    v = index["technologies"][route[0]]["research_speed_factor"]["value"]
    sc = schedule(index, route, [], 1, "1936.1.1")
    first, second = sc["lower"]["rows"]
    assert first["effective_days"] == first["base_days"]
    assert second["effective_days"] == pytest.approx(second["base_days"] / (1 + v), abs=1e-3)
    assert [x["technology"] for x in sc["route_speed_technologies"]] == route
    parallel = schedule(index, ["electronic_mechanical_engineering", "basic_machine_tools"], [], 2, "1936.1.1")
    other = parallel["lower"]["rows"][1]
    assert other["effective_days"] == other["base_days"]  # started before the speed technology completed


def test_x061_category_bonus_applies_only_to_its_category(zf, index):
    speed = resolve_research_speed(zf, index, [("aioc", "SOURCE_DERIVED")])
    assert speed["multiplier"]["value"] == 1.0
    (b,) = speed["category_bonuses"]
    assert (b["category"], b["value"]) == ("industry", 0.15)
    assert "industry" in index["technologies"]["basic_machine_tools"]["categories"]
    for tid, mult in (("basic_machine_tools", 1.15), ("electronic_mechanical_engineering", 1.0)):
        row = schedule(index, [tid], [], 1, "1936.1.1", speed)["lower"]["rows"][0]
        assert row["effective_days"] == pytest.approx(row["base_days"] / mult, abs=1e-3)

