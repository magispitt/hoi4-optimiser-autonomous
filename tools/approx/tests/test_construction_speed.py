"""Focused regressions for source-resolved construction-speed modifiers (X011, PLANNING_APPROXIMATION)."""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.construction_plan import (CIV, MIL, PlanError, build_plan, main, parse_policy,
                                            resolve_speed_modifiers, simulate)
from tools.approx.tech_schedule import date_to_day

COSTS = {CIV: 10800, MIL: 7200}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _block_value(text, block_id, key):
    m = re.search(r"\n\s*" + re.escape(block_id) + r"\s*=\s*\{", text)
    assert m, block_id
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    body = re.sub(r"#[^\n]*", "", text[m.end():i])
    v = re.search(r"\b" + re.escape(key) + r"\s*=\s*(-?[\d.]+)", body)
    assert v, (block_id, key)
    return float(v.group(1))


def test_start_technology_modifier_reread_from_source(zf):
    v = _block_value(read_member(zf, "common/technologies/industry.txt"), "construction1",
                     "production_speed_buildings_factor")
    r = resolve_speed_modifiers(zf, [], ["construction1"])
    assert r["multipliers"] == {CIV: pytest.approx(1 + v), MIL: pytest.approx(1 + v)}
    (c,) = r["contributions"]
    assert c["value"] == v and c["status"] == "SOURCE_DERIVED" and "construction1" in c["note"]


def test_start_idea_building_specific_modifier_reread_from_source(zf):
    v = _block_value(read_member(zf, "common/ideas/_economic.txt"), "partial_economic_mobilisation",
                     "production_speed_arms_factory_factor")
    r = resolve_speed_modifiers(zf, [("partial_economic_mobilisation", "SOURCE_DERIVED")], [])
    assert r["multipliers"][MIL] == pytest.approx(1 + v)
    assert r["multipliers"][CIV] == pytest.approx(1.0)   # building-specific: not applied to civilian factories


def test_default_law_contribution_is_approximated(zf):
    r = resolve_speed_modifiers(zf, [("civilian_economy", "APPROXIMATED")], [])
    assert r["contributions"] and all(c["status"] == "APPROXIMATED" for c in r["contributions"])
    # Source modifiers can be negative; they are applied as read, not hidden.
    assert any(c["value"] < 0 for c in r["contributions"])


def test_unresolved_listed(zf):
    r = resolve_speed_modifiers(zf, [("no_such_idea_xyz", "SOURCE_DERIVED")], [])
    notes = " ".join(u["note"] for u in r["unresolved"])
    assert "no source row" in notes and "infrastructure" in " ".join(str(u["value"]) for u in r["unresolved"])
    assert r["multipliers"] == {CIV: 1.0, MIL: 1.0}


def test_hand_computed_multiplier_case():
    # civ 16 -> cg 2 -> 14 factories x 4 x 1.5 = 84/day; 7200 / 84 = 85.7 -> completes on day index 85.
    r = simulate(civ=16, mil=0, start_day=date_to_day("1936.1.1"), days=120, policy=parse_policy("mil-only"),
                 cp_per_factory=4, line_cap=15, costs=COSTS, cg_fraction=0.0, cg_min_value=1, cg_min_percent=0.1,
                 speed_mult={CIV: 1.5, MIL: 1.5})
    assert r["completions"][0]["day"] - date_to_day("1936.1.1") == math.ceil(7200 / 84) - 1


def test_larger_multiplier_never_fewer_completions():
    prev = -1
    for mult in (0.5, 0.8, 1.0, 1.1, 1.5, 2.0):
        r = simulate(civ=30, mil=0, start_day=date_to_day("1936.1.1"), days=730,
                     policy=parse_policy("split", "0.5"), cp_per_factory=4, line_cap=15, costs=COSTS,
                     cg_fraction=0.3, cg_min_value=1, cg_min_percent=0.1, slots=None,
                     speed_mult={CIV: mult, MIL: mult})
        n = sum(r["completed"].values())
        assert n >= prev
        prev = n


def test_user_bonus_in_plan(zf):
    base = build_plan(zf, "ROM", 24, parse_policy("civ-first-until", "1937.1.1"))
    plus = build_plan(zf, "ROM", 24, parse_policy("civ-first-until", "1937.1.1"), construction_speed_bonus=0.2)
    mb, mp = base["inputs"]["construction_speed_multiplier"], plus["inputs"]["construction_speed_multiplier"]
    assert mb["status"] == mp["status"] == "APPROXIMATED"
    assert mp["value"][CIV] == pytest.approx(mb["value"][CIV] + 0.2)
    assert "user bonus" in mp["note"]
    tot = lambda rep: rep["final"]["value"]["civilian_factories"] + rep["final"]["value"]["military_factories"]
    assert tot(plus) >= tot(base)
    with pytest.raises(PlanError):
        build_plan(zf, "ROM", 6, parse_policy("mil-only"), construction_speed_bonus=-5)


def test_cli_flag():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--months", "6", "--policy", "mil-only",
                     "--construction-speed-bonus", "0.1", "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION"
    assert "construction_speed_contributions" in rep["inputs"]
