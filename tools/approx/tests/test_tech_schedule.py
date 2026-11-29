"""Focused regressions for the PLANNING_APPROXIMATION research-slot schedule (real pinned zip)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_index import build_index
from tools.approx.tech_path import country_context, main, plan, resolve_slots
from tools.approx.tech_schedule import (ScheduleError, completion_lower, completion_upper, date_to_day,
                                        day_to_date, schedule)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


def _route(index, targets, granted=()):
    return [r["id"] for r in plan(index, targets, granted)["route"]]


def test_defines_cited_from_source(zf, index):
    text = read_member(zf, "common/defines/00_defines.lua")
    f = float(re.search(r"BASE_YEAR_AHEAD_PENALTY_FACTOR\s*=\s*([0-9.]+)", text).group(1))
    slots = int(re.search(r"BASE_RESEARCH_SLOTS\s*=\s*(\d+)", text).group(1))
    d = index["defines"]
    assert d["BASE_YEAR_AHEAD_PENALTY_FACTOR"]["value"] == f
    assert d["BASE_YEAR_AHEAD_PENALTY_FACTOR"]["status"] == "SOURCE_DERIVED"
    assert d["BASE_RESEARCH_SLOTS"] == {"value": slots, "status": "SOURCE_DERIVED",
                                        "note": "common/defines/00_defines.lua NCountry.BASE_RESEARCH_SLOTS"}


def test_single_slot_equals_summed_base_days(index):
    route = _route(index, ["advanced_machine_tools"])
    sc = schedule(index, route, [], 1, "1940.1.1")  # all start_years <= 1939: never ahead of time
    total = sum(index["technologies"][t]["base_days"]["value"] for t in route)
    assert total == 550
    for bound in ("lower", "upper"):
        assert sc[bound]["total_days"] == total
        assert [r["slot"] for r in sc[bound]["rows"]] == [1, 1, 1]
        assert sc[bound]["completion_date"] == day_to_date(date_to_day("1940.1.1") + total)


def test_ahead_of_time_increases_duration(index):
    route = _route(index, ["advanced_machine_tools"])  # start_years 1936, 1937, 1939
    sc = schedule(index, route, [], 1, "1936.1.1")
    base = sum(index["technologies"][t]["base_days"]["value"] for t in route)
    assert base < sc["lower"]["total_days"] <= sc["upper"]["total_days"]
    pen = sc["ahead_of_time_penalty"]
    assert pen["status"] == "UNRESOLVED" and pen["value"]["factor"] == 2
    first = sc["lower"]["rows"][0]
    assert first["id"] == "basic_machine_tools" and first["duration_days"] == 165  # not ahead in 1936


def test_penalty_formulas():
    # one year ahead, fixed at start: duration = base * (1 + 2*1)
    s = date_to_day("1937.1.1")
    end, start, y = completion_upper(s, 110, 1938, 2)
    assert y == 1 and end - start == pytest.approx(min(330, 365 + 110))
    # continuous penalty lies between no penalty and the fixed-at-start multiplier
    lo = completion_lower(s, 110, 1938, 2)
    assert s + 110 < lo < s + 330
    assert completion_lower(s, 110, 1936, 2) == s + 110


@pytest.mark.parametrize("start", ["1936.1.1", "1938.6.1"])
def test_more_slots_never_slower(index, start):
    route = _route(index, ["advanced_machine_tools", "tech_signal_company", "infantry_weapons2",
                           "main_battle_tank_chassis"])
    one = schedule(index, route, [], 1, start)
    for n in (2, 3, 5):
        many = schedule(index, route, [], n, start)
        for bound in ("lower", "upper"):
            assert many[bound]["total_days"] <= one[bound]["total_days"] + 1e-6
            ends = {r["id"]: r["end_day"] for r in many[bound]["rows"]}
            for r in many[bound]["rows"]:  # prerequisites complete before a tech starts
                t = index["technologies"][r["id"]]
                for d in t["dependencies"]:
                    if d in ends:
                        assert ends[d] <= r["start_day"] + 1e-6


def test_slots_from_country_history(zf, index):
    granted, cond, cslots, cond_slots = country_context(zf, "ROM", "1936.1.1")
    n = resolve_slots(index, None, cslots, cond_slots)
    assert n["value"] == 3 and n["status"] == "SOURCE_DERIVED"
    assert resolve_slots(index, 4, cslots, cond_slots)["status"] == "APPROXIMATED"
    base = resolve_slots(index, None, None, [])
    assert base["value"] == 2 and "NCountry.BASE_RESEARCH_SLOTS" in base["note"]


def test_invalid_inputs_fail_closed(index):
    with pytest.raises(ScheduleError):
        schedule(index, ["basic_machine_tools"], [], 0, "1936.1.1")
    with pytest.raises(ScheduleError):
        schedule(index, ["basic_machine_tools"], [], 1, "1936.13.1")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--target", "basic_machine_tools", "--slots", "0", "--start", "1936.1.1"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_schedule_json():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--target", "advanced_machine_tools", "--tag", "ROM", "--start", "1936.1.1",
                     "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION"
    assert rep["research_slots"]["value"] == 3
    assert rep["schedule"]["heuristic"]["status"] == "APPROXIMATED"
    assert rep["schedule"]["research_speed_bonuses"]["status"] == "UNRESOLVED"
