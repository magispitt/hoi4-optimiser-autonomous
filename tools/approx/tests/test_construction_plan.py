"""Focused regressions for the PLANNING_APPROXIMATION construction plan (real pinned zip)."""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.construction_plan import (CIV, MIL, PlanError, build_plan, consumer_goods, main,
                                            parse_policy, simulate)
from tools.approx.tech_schedule import date_to_day

COSTS = {CIV: 10800, MIL: 7200}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _sim(civ, days, policy="mil-only", arg=None, mil=0, cp=4, cg=0.0, slots=None, cap=15):
    return simulate(civ=civ, mil=mil, start_day=date_to_day("1936.1.1"), days=days,
                    policy=parse_policy(policy, arg), cp_per_factory=cp, line_cap=cap, costs=COSTS,
                    cg_fraction=cg, cg_min_value=1, cg_min_percent=0.1, slots=slots)


def test_consumer_goods_rule():
    assert consumer_goods(10, 0.0, 1, 0.1) == 1
    assert consumer_goods(16, 0.0, 1, 0.1) == 2          # ceil(1.6)
    assert consumer_goods(11, 0.35, 1, 0.1) == 4         # ceil(3.85)
    assert consumer_goods(0, 0.35, 1, 0.1) == 0


def test_hand_computed_small_case():
    # civ 16, cg = ceil(max(1, 1.6)) = 2 -> 14 factories on one line, 14*4 = 56/day.
    # Military factory 7200 / 56 = 128.57 -> completes at the end of day index 128.
    r = _sim(16, 140)
    first = r["completions"][0]
    assert first["type"] == MIL
    assert first["day"] - date_to_day("1936.1.1") == math.ceil(7200 / 56) - 1
    assert r["completed"] == {CIV: 0, MIL: 1}
    # civ-first: 10800 / 56 = 192.86 -> day index 192; the new civ joins the pool the next day
    r = _sim(16, 200, "civ-first-until", "1937.1.1")
    assert r["completions"][0]["day"] - date_to_day("1936.1.1") == 192
    assert r["final"]["civilian_factories"] == 17


def test_line_cap_splits_lines():
    # civ 40, cg 4 -> 36 available -> lines 15, 15, 6
    r = _sim(40, 1, cp=1000)
    assert r["completed"][MIL] == 2  # 15000 and 15000 >= 7200; 6000 < 7200


def test_more_civilian_factories_never_fewer_completions():
    prev = -1
    for civ in range(5, 60, 3):
        r = _sim(civ, 365, "split", "0.5", cg=0.35)
        total = r["completed"][CIV] + r["completed"][MIL]
        assert total >= prev
        prev = total


def test_split_ratio_and_policies():
    r = _sim(60, 365, "split", "0.5", cp=5)
    assert abs(r["completed"][CIV] - r["completed"][MIL]) <= 4
    assert _sim(60, 365, "mil-only", cp=5)["completed"][CIV] == 0
    assert _sim(60, 365, "split", "1", cp=5)["completed"][MIL] == 0


def test_slots_limit_construction():
    r = _sim(60, 365, cp=5, slots=2)
    assert r["completed"][MIL] == 2
    assert r["slots_exhausted_on"] is not None
    assert r["unused_slots"] == 0


@pytest.mark.parametrize("args", [("split", "1.5"), ("split", None), ("civ-first-until", "1936.13.1"),
                                  ("civ-first-until", None), ("bogus", None)])
def test_bad_policy_fails_closed(args):
    with pytest.raises(PlanError):
        parse_policy(*args)


def test_real_tag_labels_and_simplifications(zf):
    rep = build_plan(zf, "ROM", 24, parse_policy("civ-first-until", "1937.1.1"))
    assert rep["classification"] == "PLANNING_APPROXIMATION"
    assert rep["exactness_evidence"] is False
    simp = " ".join(rep["simplifications"]["value"])
    for word in ("Consumer-goods", "Trade", "Infrastructure", "Fixed build-slot order"):
        assert word in simp
    i = rep["inputs"]
    assert i["output_per_factory_per_day"]["status"] == "APPROXIMATED"
    assert "BASE_FACTORY_SPEED" in i["output_per_factory_per_day"]["note"]
    assert i["max_factories_per_line"]["status"] == "SOURCE_DERIVED"
    assert len(rep["monthly"]["value"]) == 24
    counts = [m["civilian_factories"] + m["military_factories"] for m in rep["monthly"]["value"]]
    assert counts == sorted(counts)
    assert any(u["status"] == "UNRESOLVED" for u in rep["unresolved"])


def test_defines_and_law_value_cited_from_source(zf):
    rep = build_plan(zf, "ROM", 1, parse_policy("mil-only"))
    defines = read_member(zf, "common/defines/00_defines.lua")
    cap = int(re.search(r"MAX_CIV_FACTORIES_PER_LINE\s*=\s*(\d+)", defines).group(1))
    speed = float(re.search(r"\bBASE_FACTORY_SPEED\s*=\s*([0-9.]+)", defines).group(1))
    assert rep["inputs"]["max_factories_per_line"]["value"] == cap
    assert rep["inputs"]["output_per_factory_per_day"]["value"] == speed
    econ = read_member(zf, "common/ideas/_economic.txt")
    block = econ[econ.index("civilian_economy"):]
    v = float(re.search(r"consumer_goods_(?:factor|expected_value)\s*=\s*([0-9.]+)", block).group(1))
    cg = rep["inputs"]["consumer_goods_fraction"]
    assert cg["value"] == v and cg["status"] == "APPROXIMATED"


def test_user_inputs_override(zf):
    rep = build_plan(zf, "ROM", 6, parse_policy("mil-only"), cp_per_factory=5, consumer_fraction=0.2)
    assert rep["inputs"]["output_per_factory_per_day"]["value"] == 5
    assert rep["inputs"]["consumer_goods_fraction"]["value"] == 0.2
    with pytest.raises(PlanError):
        build_plan(zf, "ROM", 6, parse_policy("mil-only"), cp_per_factory=0)
    with pytest.raises(PlanError):
        build_plan(zf, "ROM", 0, parse_policy("mil-only"))


def test_cli(zf):
    for fmt in ("text", "json", "markdown"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--tag", "ROM", "--months", "6", "--policy", "split", "0.5", "--format", fmt]) == 0
        assert "PLANNING_APPROXIMATION" in buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "XXX", "--months", "6", "--policy", "mil-only"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
